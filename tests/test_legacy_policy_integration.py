from dataclasses import replace
from pathlib import Path

import pytest

from mtgmeta.classifier import classify_counts, classifier_digest
from mtgmeta.classifier_shadow_audit import reordered_rule_set
from mtgmeta.config import load_rule_set, parse_rule_text, RuleConfigError
from mtgmeta.consumer import identity_display_name
from mtgmeta.legacy_policy import identities, structural_rules
from mtgmeta.legacy_policy.colors import audit
from mtgmeta.mtgo.landing_editorial import _display_english
from mtgmeta.rules import ArchetypeDefinition, CardCondition, ClassificationRule, RuleSet

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rules():
    return load_rule_set(ROOT / "my_archetypes/legacy.yaml")


def test_chaos_exception_does_not_escape_painter():
    for pid, colors in [
        ("painter-combo", set()),
        ("mono-blue-tron", {"B", "R"}),
    ]:
        main = {"Chaos Defiler": 1, "Badlands": 2}
        a = audit({"main": main, "side": {}, "candidate": {"parent": pid}})
        assert {
            e["color"] for e in a["evidence"] if e["card"] == "Chaos Defiler"
        } == colors


def test_output_names_are_complete_for_statistics_and_landing():
    for row in identities().values():
        if row["subtype_id"]:
            assert (
                identity_display_name(row["parent_name"], row["english"])
                == row["english"]
            )
            assert (
                _display_english(row["parent_name"], row["english"]) == row["english"]
            )
    assert identity_display_name("Burn", "Mono-Red") == "Mono-Red Burn"


def policy_rules(*parents):
    return RuleSet("1.1.0", "legacy", parents, identity_policy="legacy-reviewed-v1")


def test_policy_does_not_resolve_real_parent_conflicts():
    def parent(pid):
        return ArchetypeDefinition(
            pid,
            pid,
            10,
            (),
            (ClassificationRule(pid, 10, None, (CardCondition("Island"),)),),
        )

    r = classify_counts(policy_rules(parent("one"), parent("two")), {"Island": 1}, {})
    assert r.status == "conflict" and {m.archetype_id for m in r.conflict_matches} == {
        "one",
        "two",
    }


def test_policy_cannot_be_attached_to_another_format():
    text = (
        (ROOT / "my_archetypes/legacy.yaml")
        .read_text(encoding="utf8")
        .replace("format: legacy", "format: modern", 1)
    )
    with pytest.raises(RuleConfigError, match="identity_policy"):
        parse_rule_text(text)


def test_digest_covers_structure_and_is_order_independent(rules):
    assert classifier_digest(rules) == classifier_digest(reordered_rule_set(rules))
    assert classifier_digest(rules) != classifier_digest(structural_rules(rules))
    source = list(rules.recognition_archetypes)
    source[0] = replace(source[0], priority=source[0].priority + 1)
    assert classifier_digest(rules) != classifier_digest(
        replace(rules, recognition_archetypes=tuple(source))
    )


def test_policy_digest_is_portable_across_checkout_line_endings(tmp_path, monkeypatch):
    import mtgmeta.legacy_policy as policy

    monkeypatch.setattr(policy, "ROOT", tmp_path)
    code = tmp_path / "policy.py"
    data = tmp_path / "facts.json"
    code.write_bytes(b"x = 1\n")
    data.write_bytes(b'{"b":2,"a":1}\n')
    before = policy.policy_subject()
    code.write_bytes(b"x = 1\r\n")
    data.write_bytes(b'{\r\n "a":1, "b":2\r\n}\r\n')
    assert policy.policy_subject() == before
    data.write_bytes(b'{"a":1,"b":3}')
    assert policy.policy_subject() != before


def test_invalid_input_is_rejected(rules):
    assert classify_counts(rules, {"Island": -1}, {}).status == "invalid_deck"


def test_unregistered_output_requires_review():
    rule = ClassificationRule("example", 1, None, (CardCondition("Island"),))
    parent = ArchetypeDefinition("unregistered", "Example", 1, (), (rule,))
    result = classify_counts(policy_rules(parent), {"Island": 1}, {})
    assert result.status == "unknown"
    assert any("legacy_identity:" in error for error in result.errors)
