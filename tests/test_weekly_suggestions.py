"""Synthetic maintenance behavior only. Suggestions cannot authorize a classification."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from mtgmeta import weekly_suggestions as advice
from mtgmeta.rules import ArchetypeDefinition, CardCondition, ClassificationRule, RuleSet
from tools.weekly_maintenance_review import complete_suggestions, render_review


def deck(ref, status, **extra):
    return dict(reference=ref, classification_status=status,
                main_deck=[{"name": name, "qty": n} for name, n in
                           (("Alpha", 4), ("Beta", 4), ("Other", 52))],
                sideboard=[{"name": "Spare", "qty": 1}], **extra)


def test_missed_recognition_branch_and_melee_color_keep_input_unchanged(tmp_path, monkeypatch):
    rule = ClassificationRule("r", 1, None, (
        CardCondition("Alpha", "main", 4), CardCondition("Beta", "main", 3),
        CardCondition("Spare", "main", 1)))
    parent = ArchetypeDefinition("family", "Family", 1, (), (rule,))
    rules = RuleSet("1.2.0", "test", (), recognition_archetypes=(parent,))
    monkeypatch.setattr(advice, "load_rule_set", lambda path: rules)
    monkeypatch.setattr(advice, "classifier_digest", lambda obj: "current")
    monkeypatch.setattr(advice, "_name_authority", lambda *_: {("family", None): {"chinese": "测试类"}})
    rows = [
        deck("mtgo:1:1", None, classification={"status": "unknown"}),
        deck("melee:1:1", "classified", identity={"parent_id": "family"}, color_review={"state": "mismatch"}),
        deck("mtgo:1:2", "classified", priority_reasons=["multiple_matches", "overridden_matches"],
             identity={"parent_id": "other"}, color_review={"state": "allowed"}),
        deck("mtgo:1:3", "invalid_deck"),
        deck("melee:1:2", "classified", color_review={"state": "incomplete"}),
        deck("mtgo:1:4", "unknown"),
        deck("mtgo:1:5", "unknown"),
    ]
    rows[2]["main_deck"] = [{"name": "Different", "qty": 60}]
    rows[-2]["sideboard"] = None
    rows[-1]["sideboard"] = []
    saved = deepcopy(rows)
    info = {"rules_path": "rules.yaml", "subject_digest": "current"}
    labels = advice.suggest(tmp_path, "test", "2026-W01", info, rows)
    assert labels == {"mtgo:1:1": "测试类", "melee:1:1": "测试类", "mtgo:1:5": "保留 Unknown"}
    assert rows == saved
    with pytest.raises(ValueError, match="snapshot"):
        advice.suggest(tmp_path, "test", "2026-W01", dict(info, subject_digest="old"), rows)


def test_conflict_compares_only_tied_candidates_and_abstains_on_a_draw(monkeypatch):
    a, b = ("a", None), ("b", None)
    row = deck("melee:1:2", "conflict")
    matches = [SimpleNamespace(archetype_id=x, subtype_id=None, evidence=(1, 2)) for x in ("a", "b")]
    monkeypatch.setattr(advice, "classify_deck", lambda *_: SimpleNamespace(top_priority_matches=matches))
    options = advice._candidates(None, row, {}, {})
    assert advice._pick(row, options, {("unrelated", None): (60, 15)}) is None
    assert advice._pick(row, options, {a: (58, 12), b: (58, 13)}) == b


def test_history_is_not_a_source_of_future_or_reclassified_labels(tmp_path):
    directory = tmp_path / "stats/test/mtgo/top8"
    directory.mkdir(parents=True)
    placement = {"identity": {"parent_id": "a"}, "exact_deck": deck("ref", "classified")}
    for week, digest in [("2026-W01", "A"), ("2025-W52", "A"), ("2025-W51", "B"), ("2025-W39", "A")]:
        item = dict(week=week, format="test", classifier_digest=digest, events=[{"placements": [placement]}])
        (directory / (week + ".json")).write_text(json.dumps(item), encoding="utf8")
    peers = list(advice._history(tmp_path, "test", "2026-W01", "A"))
    assert len(peers) == 1 and peers[0][0] == ("a", None)


def test_completion_is_private_bound_and_cannot_extend_to_another_record():
    material = {"suggestions": {"a": None, "b": "原名"}, "members": [{"packet": {"digest": "fixed"}}]}
    raw = json.dumps(material).encode()
    updates = {"sha256": sha256(raw).hexdigest(), "labels": {"a": "新类", "b": "乙"}}
    updated = complete_suggestions(raw, updates)
    assert updated["suggestions"] == updates["labels"]
    assert material["suggestions"]["a"] is None and updated["members"] == material["members"]
    for labels in [{}, {"a": ""}, {"a": "甲", "extra": "乙"}]:
        with pytest.raises(ValueError):
            complete_suggestions(raw, dict(updates, labels=labels))
    with pytest.raises(ValueError, match="snapshot"):
        complete_suggestions(b"changed", updates)
    updated["suggestions"]["a"] = "</script><script>alert(1)</script>"
    assert "</script><script>alert" not in render_review(updated, kind="classification")


@pytest.mark.skipif(not shutil.which("node"), reason="The shared browser helpers require JavaScript")
def test_normal_precedence_is_silent_but_other_hints_and_priority_survive():
    html = (Path(__file__).parents[1] / "tools/weekly_review_web.html").read_text(encoding="utf8")
    common = html.split("<script>", 1)[1].split("</script>", 1)[0]
    checks = """
    const assert = require('node:assert/strict');
    const r = {reference:'ref', priority_reasons:['multiple_matches','overridden_matches']};
    assert.equal(reviewHint(r,{}), '');
    assert.equal(reviewMode(r,'priority'),false);
    r.priority_reasons.push('classification_conflict');
    assert.equal(reviewMode(r,'priority'),true);
    assert.equal(reviewHint(r,{ref:'测试甲'}), '分类冲突 · 建议分类　测试甲');
    r.priority_reasons = ['multiple_matches','color_mismatch'];
    r.color_review = {state:'mismatch', registered:'WG', actual:'WUG'};
    assert.equal(reviewHint(r,{ref:'测试乙'}), '颜色不符 · 登记 WG / 计算 WUG · 建议分类　测试乙');
    r.priority_reasons = ['unknown'];
    assert.equal(reviewHint(r,{ref:'测试丙'}), '未知分类 · 建议分类　测试丙');
    assert.equal(reviewHint(r,undefined), '未知分类');
    """
    subprocess.run(["node", "-"], input=(common + checks).encode(), check=True)
