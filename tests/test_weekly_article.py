"""Synthetic writing and revision cases, independent of historical classification results."""
import json

import pytest

from tools.weekly_maintenance import main
from tools.weekly_article import compare, render
from tools.weekly_article_images import changed_images


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_replacements_verify_scope_and_earlier_images(tmp_path):
    from hashlib import sha256

    first = {"a.png": sha256(b"a").hexdigest(), "b.png": sha256(b"b").hexdigest()}
    for name in first:
        (tmp_path / name).write_bytes(name[0].encode())
    put(tmp_path / "verification.json", {"week": "2026-W20", "images": first})
    assert changed_images(tmp_path, "2026-W20", first) == []
    assert changed_images(tmp_path, "2026-W20", {**first, "b.png": "new"}) == ["b.png"]
    with pytest.raises(ValueError, match="same week"):
        changed_images(tmp_path, "2026-W21", first)
    (tmp_path / "a.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        changed_images(tmp_path, "2026-W20", first)


@pytest.fixture
def batch(tmp_path):
    site = tmp_path / "site"
    token = "deck:" + "a" * 20
    cards = ["A", "B", "C", "D"]
    deck = dict(token=token, event_id="1", final_rank=1, parent_id="test", player="P <1>",
                display_name="test", main_deck=[{"name": n, "qty": 2} for n in cards[:3]],
                side_deck=[{"name": "D", "qty": 1}])
    item = dict(destination_id=token, parent_id="test", category="new_technology",
                featured_cards=cards, positioning={"zh": "短评"})
    review = dict(top_copy={"items": [{"text": {"zh": "查看牌表" + token}}]},
                  features={"items": [item]})
    src = dict(format="modern", week={"id": "2026-W20"}, review=review, all_top8=[deck],
               bindings={"classifier_digest": "rules", "source_event_ids": ["1"]})
    stats = site / "stats/modern"
    put(site / "assets/card-localization/cards.json", {"D": {"zh_name": "备牌名称"}})
    put(stats / "archetype_names.json", {"names": [{"identity_id": "test", "display": {"zh": "测试"}}]})
    put(stats / "mtgo/range_1w.json", dict(format="modern", classifier_digest="rules",
                                          period={"start": "2026-05-11", "end": "2026-05-17"}))
    row = dict(rank=1, identity={"parent_id": "test"},
               exact_deck=dict(player=deck["player"], main_deck=deck["main_deck"], sideboard=deck["side_deck"]))
    put(stats / "mtgo/top8/2026-W20.json", dict(classifier_digest="rules",
                                               events=[dict(event_id="1", placements=[row])]))
    plan = dict(week="2026-W20", mtgo_formats=["modern"])
    notes = {"modern": {"reasons": {token: "差异 <b> & 依据"}}}
    return plan, site, src, notes


def test_writing_outputs_and_cli_do_not_publish_or_overwrite(tmp_path, batch):
    plan, site, src, notes = batch
    target = tmp_path / "draft"
    args = ["article-copy", "draft", "--plan", str(put(tmp_path / "plan.json", plan)),
            "--source", str(put(tmp_path / "source.json", src)), "--notes", str(put(tmp_path / "notes.json", notes)),
            "--site", str(site), "--output", str(target)]
    assert main(args) == 0
    html = (target / "index.html").read_text("utf8")
    assert "差异 &lt;b&gt; &amp; 依据" in html and "P &lt;1&gt;" in html
    assert "备牌名称 / D（备牌1张）" in html and "deck:" not in html
    assert main(args) == 2
    assert main([*args[:-1], str(site / "private")]) == 2
    assert not (site / "private").exists()
    assert not (site / "stats/modern/mtgo/landing").exists()


def test_reject_missing_and_stale_decks_and_allow_explicit_empty(tmp_path, batch):
    plan, site, src, notes = batch
    output = tmp_path / "result"

    def execute():
        render("handoff", plan, site, output, sources=[src], notes=notes)

    src["all_top8"][0]["player"] = "other"
    with pytest.raises(ValueError, match="stale"):
        execute()
    src["all_top8"][0]["player"] = "P <1>"
    src["review"]["features"]["items"][0]["featured_cards"][0] = "absent"
    with pytest.raises(ValueError, match="lacks"):
        execute()
    src["review"]["features"]["items"] = []
    with pytest.raises(ValueError, match="empty"):
        execute()
    src["review"]["features"]["explicit_empty"] = True
    with pytest.raises(ValueError, match="unresolved"):
        execute()
    src["review"]["top_copy"]["items"][0]["text"]["zh"] = "本周综述"
    execute()
    assert "本周无 Feature" in (output / "copy.txt").read_text("utf8")


def test_recap_distinguishes_lists_categories_and_reordered_decks(batch):
    deck = batch[2]["all_top8"][0]
    item = dict(deck=deck, title="同名", short="短评", cards=["A", "B", "C", "D"], category="新科技")
    second = dict(item, deck=dict(deck, event_id="2"))
    reordered = dict(deck, main_deck=deck["main_deck"][::-1])
    result = compare({"first": item, "second": second},
                     {"renumbered": dict(item, category="新套牌", deck=reordered),
                      "third": dict(item, deck=dict(deck, final_rank=3))})
    assert [r["status"] for r in result] == ["属性变化", "仅初稿", "定稿新增"]
