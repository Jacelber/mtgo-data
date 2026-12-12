"""Independent metadata and observations, without retained classification answers."""
from types import SimpleNamespace

import pytest
import yaml

from mtgmeta.color_review import (
    LEGACY_WARNING, compare_colors, inspect_result, review_counts, review_palette, review_rows,
)
from mtgmeta.mana_identity import DEFAULT_CONFIG


def palette(tmp_path, variants):
    path = tmp_path / DEFAULT_CONFIG
    path.parent.mkdir(exist_ok=True)
    fmt = {"approved": {"family": ["w", "u"], "family/child": ["u"], "artifact": ["c"]},
           "review_alternatives": variants}
    path.write_text(yaml.safe_dump({"schema_version": "1.0", "formats": {"demo": fmt}}))
    return review_palette(tmp_path, "demo")


def test_exact_leaf_comparison_and_approved_alternatives(tmp_path):
    colors = palette(tmp_path, {"family": [["w"]]})
    obs = {"colors": "W", "internal_colors": "WUB", "source_colors": "R"}
    assert compare_colors(colors, "family", None, obs)["state"] == "allowed"
    assert compare_colors(colors, "family", None, {"colors": "WU"})["state"] == "match"
    assert compare_colors(colors, "family", None, {"colors": "U"})["absent"] == "W"
    assert compare_colors(colors, "family", "child", obs)["state"] == "mismatch"
    assert compare_colors(colors, "family", "missing", obs)["state"] == "incomplete"
    assert compare_colors(colors, "artifact", None, {"colors": "C"})["state"] == "match"
    for value in ({}, {"colors": "C", "missing": ["A"]}, {"colors": "C", "unresolved": ["B"]}):
        assert compare_colors(colors, "artifact", None, value)["state"] == "incomplete"


@pytest.mark.parametrize("extras", [{"absent": [["b"]]}, {"family": [["w", "u"]]},
                                    {"family": [[]]}, {"family": [["c", "g"]]}])
def test_alternatives_must_be_explicit_and_valid(tmp_path, extras):
    with pytest.raises(ValueError):
        palette(tmp_path, extras)


def test_final_output_evidence_and_queue_are_independent_of_legacy_hints():
    observation = {"colors": "UBR", "contributions": [
        {"zone": "main", "card": "A", "colors": ("blue", "black"), "quantity": 2},
        {"zone": "side", "card": "B", "colors": ("black",), "quantity": 1},
        {"zone": "main", "card": "C", "colors": ("blue",), "quantity": 3},
    ], "extra_uses": [{"zone": "side", "card": "D", "colors": "R", "quantity": 1}]}
    result = SimpleNamespace(status="classified", archetype_id="family", subtype_id="child",
                             identity_diagnostics={"observation": observation, "review_checks": []})
    check = inspect_result({"family/child": ("U",)}, result)
    assert check["extra"] == "BR"
    assert [(e["card"], e["zone"], e["quantity"], e["colors"]) for e in check["evidence"]] == [
        ("A", "main", 2, "B"), ("B", "side", 1, "B"), ("D", "side", 1, "R")]
    rows = [{"source_locator": "1", "classification_status": "classified", "priority_reasons": []},
            {"source_locator": "2", "classification": {"status": "unknown"}, "priority_reasons": ["unknown"]},
            {"source_locator": "3", "classification_status": "classified",
             "priority_reasons": [LEGACY_WARNING, "multiple_matches"]}]
    shown = review_rows(rows, {"1": check, "3": {"state": "allowed"}})
    assert review_counts(shown) == {"unknown": 1, "mismatch": 1, "allowed": 1, "incomplete": 0}
    assert shown[0]["priority_reasons"] == ["color_mismatch"]
    assert shown[2]["priority_reasons"] == ["multiple_matches"]
    assert rows[0]["priority_reasons"] == []
    result.status = "unknown"
    assert inspect_result({}, result) is None
