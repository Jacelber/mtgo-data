from dataclasses import replace
from pathlib import Path

import pytest

from mtgmeta.classifier import ClassificationResult
from mtgmeta.classifier_cards import use_card_facts
from mtgmeta.config import load_rule_set
from mtgmeta.legacy_policy.reviewed_extensions import resolve_unclassified

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rules():
    return load_rule_set(ROOT / "my_archetypes/legacy.yaml")


def unknown():
    return ClassificationResult(
        "unknown", None, None, None, None, None, None, (), (), (), (), None, False
    )


def test_fallback_preserves_existing_results_and_unrelated_conflicts(rules):
    with use_card_facts(rules.facts):
        m, s = {"Island": 1}, {}
        accepted = replace(unknown(), status="classified", archetype_id="existing")
        assert resolve_unclassified(m, s, accepted) is accepted
        conflict = replace(
            unknown(), status="conflict", conflict_kind="parent_archetype"
        )
        assert resolve_unclassified(m, s, conflict) is conflict
        invalid = replace(unknown(), status="invalid_deck")
        assert resolve_unclassified(m, s, invalid) is invalid


def test_overlapping_extension_targets_remain_a_conflict(rules, monkeypatch):
    from mtgmeta.legacy_policy import reviewed_extensions

    definitions = [
        {"id": "test-burn", "parent": "burn", "main_min": {"Lightning Bolt": 4}},
        {
            "id": "test-prowess",
            "parent": "mono-red-prowess",
            "main_min": {"Lightning Bolt": 4},
        },
    ]
    with use_card_facts(rules.facts):
        for order in [definitions, list(reversed(definitions))]:
            monkeypatch.setattr(reviewed_extensions, "definitions", lambda: order)
            result = resolve_unclassified({"Lightning Bolt": 4}, {}, unknown())
            assert result.status == "conflict"
            assert {m.archetype_id for m in result.conflict_matches} == {
                "burn",
                "mono-red-prowess",
            }
