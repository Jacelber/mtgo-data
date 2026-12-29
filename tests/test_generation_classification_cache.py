"""Synthetic, independent inputs for the lifetime and identity of a generation cache."""
from dataclasses import replace

import pytest

from mtgmeta import classifier
from mtgmeta.classifier_cards import card_facts
from mtgmeta.rules import ArchetypeDefinition, CardCondition, ClassificationRule, RuleSet


def test_cache_matches_normalized_zones_and_isolates_rule_inputs(monkeypatch):
    rules = RuleSet("1.0.0", "standard", ())
    cache = classifier.ClassificationCache("standard")
    a = {"name": "Signal", "qty": 2}
    b = {"name": "Other", "qty": 1}
    deck = {"main_deck": [a, b], "sideboard": [b]}
    original = classifier.classify_counts
    calls = []

    def observed(rules, main, side):
        calls.append(rules.format)
        return original(rules, main, side)

    monkeypatch.setattr(classifier, "classify_counts", observed)
    with cache.activate():
        first = classifier.classify_deck(rules, deck)
        assert first.status == "unknown"
        reordered = dict(deck, main_deck=[b, a], player="Different player")
        assert classifier.classify_deck(replace(rules), reordered) == first
        assert len(calls) == 1
        for change in ({"sideboard": []}, {"main_deck": [b], "sideboard": [a, b]},
                       {"main_deck": [dict(a, qty=1), b]}):
            classifier.classify_deck(rules, {**deck, **change})
        assert len(calls) == 4
        classifier.classify_deck(replace(rules, format="modern"), deck)
        classifier.classify_deck(rules, deck)
        assert len(calls) == 5
        changed = replace(rules, schema_version="1.1.0")
        classifier.classify_deck(changed, deck)
        facts = replace(card_facts(), digest="f" * 64)
        classifier.classify_deck(replace(changed, facts=facts), deck)
        assert len(calls) == 7
        invalid = classifier.classify_deck(rules, {"main_deck": [{}]})
        assert invalid.status == "invalid_deck"


def test_report_ids_and_unknown_lists_share_the_rule_snapshot():
    from mtgmeta.reports import build_classification_reports

    ambient = card_facts()
    facts = replace(ambient, names={"Local Signal": "Local Signal"}, digest="a" * 64)
    rules = RuleSet("1.0.0", "standard", (), facts=facts)

    def record(name):
        deck = {"main_deck": [{"name": name, "qty": 1}]}
        events = [("example.json", {"players": [deck]})]
        return build_classification_reports(events, rules)["unknown_decks"]["records"][0]

    canonical = record("Local Signal")
    assert record("LOCAL SIGNAL") == canonical
    assert canonical["main_deck"] == [{"name": "Local Signal", "quantity": 1}]
    assert card_facts() is ambient


def test_conflict_evidence_and_priority_changes_within_one_format():
    def parent(name, priority):
        rule = ClassificationRule(
            id=name + "-rule", priority=priority, subtype_id=None,
            conditions=(CardCondition(card="Signal", zone="main"),),
        )
        return ArchetypeDefinition(
            id=name, name=name, priority=priority, subtypes=(), rules=(rule,)
        )

    deck = {"main_deck": [{"name": "Signal", "qty": 1}]}
    tied = RuleSet("1.1.0", "standard", (parent("a", 10), parent("b", 10)))
    distinct = replace(tied, archetypes=(parent("a", 10), parent("b", 20)))
    expected = classifier.classify_deck(tied, deck)
    assert expected.status == "conflict" and len(expected.conflict_matches) == 2
    with classifier.ClassificationCache("standard").activate():
        assert classifier.classify_deck(tied, deck) == expected
        assert classifier.classify_deck(replace(tied), deck) == expected
        result = classifier.classify_deck(distinct, deck)
        assert result.archetype_id == "b" and len(result.overridden_matches) == 1


def test_failed_classification_is_not_cached_or_left_active(monkeypatch):
    rules = RuleSet("1.0.0", "standard", ())
    cache = classifier.ClassificationCache("standard")
    original = classifier.classify_counts
    calls = []

    def interrupted(*args):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("interrupted")
        return original(*args)

    monkeypatch.setattr(classifier, "classify_counts", interrupted)
    with pytest.raises(ValueError, match="interrupted"), cache.activate():
        classifier.classify_deck(rules, {})
    classifier.classify_deck(rules, {})
    with cache.activate():
        classifier.classify_deck(rules, {})
        classifier.classify_deck(rules, {})
    classifier.classify_deck(rules, {})
    assert len(calls) == 4
