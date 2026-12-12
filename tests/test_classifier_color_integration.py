"""Review evidence and classifier digest integration."""

from dataclasses import replace
from pathlib import Path

from mtgmeta.classifier import classify_deck, classifier_digest, identity_review_payload
from mtgmeta.config import load_rule_set
from mtgmeta.melee.classification import _classification_record
from mtgmeta.rules import ArchetypeDefinition, CardCondition, ClassificationRule, RuleSet
from mtgmeta.weekly_review import _classification, _priority_reasons

ROOT = Path(__file__).resolve().parents[1]


def test_review_evidence_survives_both_sources_and_ignores_player_metadata():
    rule = ClassificationRule("route", 1, None, (CardCondition("Island"),))
    parent = ArchetypeDefinition("example", "Example", 1, (), (rule,))
    rules = RuleSet("1.1.0", "modern", (parent,))
    deck = {"main_deck": [{"name": "Island", "qty": 1}], "sideboard": []}
    result = classify_deck(rules, deck)
    assert result.status == "classified"
    assert result == classify_deck(rules, dict(deck, player="other", event_id="2", rank=7))

    diagnostics = {
        "observation": {
            "colors": "U", "internal_colors": "U", "source_colors": "UB",
            "missing": [], "unresolved": [],
        },
        "policy": "example",
        "review_checks": ["check_source"],
    }
    result = replace(result, identity_diagnostics=diagnostics)
    evidence = identity_review_payload(result)
    assert evidence["colors"] == "U"
    assert _classification(result)["identity_review"] == evidence
    assert _classification_record("player", result, deck)["identity_review"] == evidence
    assert "check_source" in _priority_reasons(result)


def test_unified_digest_binds_recognition_and_policy():
    rules = load_rule_set(ROOT / "my_archetypes/modern.yaml")
    assert classifier_digest(rules) != classifier_digest(rules.color_context.base)
    changed = replace(
        rules.color_context.base, archetypes=rules.color_context.base.archetypes[1:]
    )
    assert classifier_digest(changed) != classifier_digest(rules.color_context.base)
