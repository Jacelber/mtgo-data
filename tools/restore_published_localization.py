"""Recover a reviewed subset of the public snapshot. No private credentials.

The reviewed receipt binds the *independently resolved* map, not just the
deployed bytes. Never derive a receipt from a public download alone.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlsplit

if __package__:
    from . import build_simple_card_localization as b
else:
    import build_simple_card_localization as b

ORIGIN = "https://jacelber.github.io/mtgo-data/assets/card-localization/"
RECEIPT = Path(__file__).with_name("published_localization.json")


def digest(value):
    return b._sha256_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":")).encode())


def metadata(entry):
    return {k: v for k, v in entry.items() if k != "local_image"}


def updated(entry, timestamp):
    value = metadata(entry)
    if timestamp is not None:
        url = value["image_url"]
        if not re.fullmatch(r"ts=[0-9]+", urlsplit(url).query) or not re.fullmatch(
                r"[0-9]{1,20}", timestamp):
            raise ValueError("invalid timestamp correction")
        value["image_url"] = urlsplit(url)._replace(query="ts=" + timestamp).geturl()
    return value


def audit(public, verified, root, *, reviewed=None):
    """Offline review only. verified must be the independent clean build."""
    # Only use exact old bytes reviewed against this card and fresh rendering.
    pending = dict(reviewed or {})
    old = b._verify_bundle_structure(public)
    fresh = b.verify_bundle(root, verified)
    selected, corrections, images, editions = {}, {}, {}, {}
    for name in sorted(old.keys() & fresh.keys()):
        before, after = old[name], metadata(fresh[name])
        if metadata(before) != after:
            query = urlsplit(after.get("image_url", "")).query
            if (re.fullmatch(r"ts=[0-9]+", query)
                    and re.fullmatch(r"ts=[0-9]+", urlsplit(before.get("image_url", "")).query)
                    and updated(before, query[3:]) == after):
                corrections[name] = query[3:]
            elif (before["zh_name"] == after["zh_name"]
                  and "mtgch_url" in after and "image_url" in after):
                # Keep the independently resolved edition. A second, smaller
                # batch can return a different printing of the same card.
                editions[name] = {k: after[k] for k in ("mtgch_url", "image_url")}
            else:
                continue
        selected[name] = after
        key = b._image_file_name(name)
        path = f"{b.PUBLIC_PREFIX}/images/{key}"
        if before.get("local_image") == fresh[name].get("local_image") == path:
            sha = b._sha256_file(verified / "images" / key)
            original = b._sha256_file(public / "images" / key)
            if sha == original:
                images[key] = sha
            elif name in pending and pending[name] == [original, sha]:
                images[key] = original
                del pending[name]
    if pending:
        raise ValueError("reviewed image pair no longer matches")
    return {"version": 2, "editions": editions, "contract": b.seed_compatibility(root),
            "public_sha256": b._sha256_file(public / b.LOOKUP_FILE),
            "exclude": sorted(old.keys() - selected.keys()),
            "timestamps": corrections, "resolved_sha256": digest(selected),
            "images": images}


def get(relative):
    time.sleep(b.IMAGE_REQUEST_INTERVAL_SECONDS)
    return b._download(ORIGIN + relative, {}, 16 * 1024 * 1024
                       if relative == b.LOOKUP_FILE else b.MAX_IMAGE_BYTES)


def restore(root, output, receipt, fetch=get):
    if receipt["version"] != 2 or receipt["contract"] != b.seed_compatibility(root):
        raise ValueError("public localization receipt incompatible")
    raw = fetch(b.LOOKUP_FILE)
    if b._sha256_bytes(raw) != receipt["public_sha256"]:
        raise ValueError("published snapshot changed")
    old = json.loads(raw)
    excluded = set(receipt["exclude"])
    selected = {n: updated(v, receipt["timestamps"].get(n))
                for n, v in old.items() if n not in excluded}
    for name, edition in receipt["editions"].items():
        if name in receipt["timestamps"] or set(edition) != {"mtgch_url", "image_url"}:
            raise ValueError("invalid verified edition")
        selected[name].update(edition)
    if digest(selected) != receipt["resolved_sha256"]:
        raise ValueError("resolved snapshot digest mismatch")
    hot = set(b.current_landing_names(root))
    desired = set(b.product_card_names(root))
    lookup = {n: v for n, v in selected.items() if n in desired}
    missing = reused = 0
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp)
        for name in sorted(hot & lookup.keys()):
            key = b._image_file_name(name)
            sha = receipt["images"].get(key)
            if not sha or old[name].get("local_image") != f"{b.PUBLIC_PREFIX}/images/{key}":
                continue
            if missing >= 3:
                break
            try:
                data = fetch("images/" + key)
                if b._sha256_bytes(data) != sha:
                    raise ValueError("damaged image")
                b._valid_webp(data, name)
            except (ValueError, OSError):
                missing += 1
                continue
            (bundle / "images").mkdir(exist_ok=True)
            (bundle / "images" / key).write_bytes(data)
            lookup[name]["local_image"] = old[name]["local_image"]
            reused += 1
        b._write_json(bundle / b.LOOKUP_FILE, lookup)
        b.write_seed(root, bundle, output)
    print(f"Published snapshot: names={len(lookup)} images={reused} damaged_or_missing={missing}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    restore(b.ROOT, args.output, json.loads(RECEIPT.read_bytes()))
