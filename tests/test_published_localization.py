import json

import pytest

from tools import build_simple_card_localization as b
from tools import restore_published_localization as published

IMAGE = b"RIFF\x04\x00\x00\x00WEBP"
URL = "https://images.mtgch.com/zhs/sample.webp?ts="
NAME = "Island"


def bundle(folder, ts, data=IMAGE):
    target = folder / "images" / b._image_file_name(NAME)
    target.parent.mkdir(parents=True)
    target.write_bytes(data)
    b._write_json(folder / b.LOOKUP_FILE, {
        NAME: {"zh_name": "海岛", "image_url": URL + ts,
               "local_image": b.PUBLIC_PREFIX + "/images/" + target.name},
        "Plains": {"zh_name": "平原"},
    })
    return folder


@pytest.fixture
def pair(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "product_card_names", lambda root: [NAME, "Plains"])
    monkeypatch.setattr(b, "current_landing_names", lambda root: [NAME])
    public = bundle(tmp_path / "public", "1")
    verified = bundle(tmp_path / "clean", "2")
    receipt = published.audit(public, verified, b.ROOT)
    return public, receipt


def forbidden(*_):
    raise AssertionError("unexpected request")


def test_restore_same_image_then_new_demand(pair, tmp_path, monkeypatch):
    public, receipt = pair
    seed = tmp_path / "seed"
    published.restore(b.ROOT, seed, receipt, lambda p: (public / p).read_bytes())
    assert b.verify_seed(b.ROOT, seed)[NAME]["image_url"] == URL + "2"
    monkeypatch.setattr(b, "product_card_names", lambda root: [NAME, "Swamp"])
    requests = []

    def fetch(names, page):
        requests.extend(names)
        return {"page": 1, "total_pages": 1, "items": [
            {"display_name": "Swamp", "display_name_zh": "沼泽"}]}

    out = tmp_path / "out"
    result = b.build_bundle(b.ROOT, out, seed=seed, fetch_page=fetch, fetch_image=forbidden)
    assert requests == ["Swamp"]
    assert set(result) == {NAME, "Swamp"}
    assert b.verify_seed(b.ROOT, seed)["Plains"]["zh_name"] == "平原"


@pytest.mark.parametrize("field", ["contract", "public_sha256", "resolved_sha256", "timestamps"])
def test_reject_untrusted(pair, tmp_path, field):
    public, receipt = pair
    receipt[field] = {NAME: "99"} if field == "timestamps" else "invalid"
    with pytest.raises(ValueError):
        published.restore(b.ROOT, tmp_path / "seed", receipt, lambda p: (public / p).read_bytes())
    assert not (tmp_path / "seed").exists()


@pytest.mark.parametrize("broken", ["missing", "changed"])
def test_only_redownload_damaged_image(pair, tmp_path, broken):
    public, receipt = pair
    seed = tmp_path / "seed"

    def read(path):
        if path.startswith("images/"):
            if broken == "missing":
                raise FileNotFoundError
            return IMAGE + b"different"
        return (public / path).read_bytes()

    published.restore(b.ROOT, seed, receipt, read)
    requests = []
    b.build_bundle(b.ROOT, tmp_path / "out", seed=seed, fetch_page=forbidden,
                   fetch_image=lambda url: requests.append(url) or IMAGE)
    assert requests == [URL + "2"]


def test_changed_mapping_or_pixels_not_certified(pair, tmp_path):
    public, _ = pair
    changed = bundle(tmp_path / "other", "3", data=IMAGE + b"changed")
    assert not published.audit(public, changed, b.ROOT)["images"]
    path = changed / b.LOOKUP_FILE
    value = json.loads(path.read_bytes())
    value[NAME]["zh_name"] = "更正"
    b._write_json(path, value)
    assert published.audit(public, changed, b.ROOT)["exclude"] == [NAME]


def test_refresh_once_with_atomic_failure(pair, tmp_path, monkeypatch):
    public, receipt = pair
    seed = tmp_path / "seed"
    published.restore(b.ROOT, seed, receipt, lambda p: (public / p).read_bytes())
    before = b.cache_subject(b.ROOT)
    monkeypatch.setattr(b, "refresh_requests", lambda _: {NAME: "fix-1"})
    assert b.cache_subject(b.ROOT)["subject_sha256"] != before["subject_sha256"]
    calls = []

    def fetch(names, page):
        calls.extend(names)
        return {"page": 1, "total_pages": 1, "items": [
            {"display_name": NAME, "display_name_zh": "新海岛", "image_url": URL + "3"}]}

    out = tmp_path / "out"
    with pytest.raises(TimeoutError):
        b.build_bundle(b.ROOT, out, seed=seed, fetch_page=fetch,
                       fetch_image=lambda _: (_ for _ in ()).throw(TimeoutError()))
    assert not out.exists()
    assert b.verify_seed(b.ROOT, seed)[NAME]["zh_name"] == "海岛"
    result = b.build_bundle(b.ROOT, out, seed=seed, fetch_page=forbidden, fetch_image=lambda _: IMAGE)
    assert calls == [NAME] and result[NAME]["zh_name"] == "新海岛"
    next_seed = tmp_path / "next"
    b.write_seed(b.ROOT, out, next_seed, completed_refresh=b.refresh_requests(b.ROOT))
    assert b.build_bundle(b.ROOT, tmp_path / "again", seed=next_seed, fetch_page=forbidden,
                          fetch_image=forbidden) == result


def test_swapped_image_name_rejected(pair):
    public, _ = pair
    path = public / b.LOOKUP_FILE
    value = json.loads(path.read_bytes())
    value["Plains"], value[NAME] = value[NAME], value["Plains"]
    b._write_json(path, value)
    with pytest.raises(ValueError, match="different key"):
        b.verify_bundle(b.ROOT, public)


def test_failed_refresh_never_promotes(pair, tmp_path, monkeypatch):
    public, receipt = pair
    seed = tmp_path / "seed"
    published.restore(b.ROOT, seed, receipt, lambda p: (public / p).read_bytes())
    monkeypatch.setattr(b, "refresh_requests", lambda _: {NAME: "r2"})
    out = tmp_path / "incomplete"
    with pytest.raises(ValueError, match="did not resolve"):
        b.build_bundle(b.ROOT, out, seed=seed,
                       fetch_page=lambda *_: {"page": 1, "total_pages": 0, "items": []})
    assert not out.exists()
    assert b.verify_seed(b.ROOT, seed)[NAME]["zh_name"] == "海岛"


def test_weekly_rejects_old_seed_then_recovers(pair, tmp_path, monkeypatch):
    from tools.delivery import resources

    public, receipt = pair
    path = tmp_path / "receipt"
    b._write_json(path, receipt)
    monkeypatch.setattr(published, "RECEIPT", path)
    original = published.restore
    monkeypatch.setattr(published, "restore", lambda root, dest, r:
                        original(root, dest, r, lambda p: (public / p).read_bytes()))
    old = tmp_path / "old"
    b.write_seed(b.ROOT, public, old)
    meta = json.loads((old / b.SEED_FILE).read_bytes())
    meta["compatibility"] = {}
    b._write_json(old / b.SEED_FILE, meta)
    monkeypatch.setattr(resources, "trusted_cache", lambda *a, **kw:
                        old if kw.get("exact", "").endswith("seed-v1") else None)
    monkeypatch.setattr(b.urllib.request, "urlopen", forbidden)
    dest = resources.prepare_localization(b.ROOT, tmp_path, "Jacelber/mtgo-data")
    assert b.verify_bundle(b.ROOT, dest)[NAME]["image_url"] == URL + "2"


def test_verified_edition_survives_batch_change(pair, tmp_path):
    public, _ = pair
    other = bundle(tmp_path / "different", "4")
    path = other / b.LOOKUP_FILE
    data = json.loads(path.read_bytes())
    data[NAME].update(mtgch_url="https://mtgch.com/card/SET/100/",
                      image_url="https://images.mtgch.com/zhs/another.webp")
    b._write_json(path, data)
    receipt = published.audit(public, other, b.ROOT)
    seed = tmp_path / "seed"
    published.restore(b.ROOT, seed, receipt, lambda p: (public / p).read_bytes())
    assert b.verify_seed(b.ROOT, seed) == data
    receipt["editions"][NAME]["image_url"] = URL + "3"
    with pytest.raises(ValueError, match="digest mismatch"):
        published.restore(b.ROOT, tmp_path / "unsafe", receipt, lambda p: (public / p).read_bytes())


def test_retain_reviewed_previous_printing_only(pair, tmp_path):
    public, _ = pair
    other = IMAGE + b"new"
    verified = bundle(tmp_path / "different", "3", data=other)
    pin = [b._sha256_bytes(IMAGE), b._sha256_bytes(other)]
    receipt = published.audit(public, verified, b.ROOT, reviewed={NAME: pin})
    seed = tmp_path / "seed"
    published.restore(b.ROOT, seed, receipt, lambda p: (public / p).read_bytes())
    out = tmp_path / "out"
    result = b.build_bundle(b.ROOT, out, seed=seed, fetch_page=forbidden, fetch_image=forbidden)
    assert result[NAME]["image_url"] == URL + "3"
    assert (out / "images" / b._image_file_name(NAME)).read_bytes() == IMAGE
    for wrong in ({NAME: pin[::-1]}, {"Plains": pin}, {NAME: [pin[0], "stale"]}):
        with pytest.raises(ValueError, match="reviewed image pair"):
            published.audit(public, verified, b.ROOT, reviewed=wrong)
    rejected = tmp_path / "rejected"
    published.restore(b.ROOT, rejected, receipt,
                      lambda p: other if p.startswith("images/") else (public / p).read_bytes())
    assert "local_image" not in b.verify_seed(b.ROOT, rejected)[NAME]
