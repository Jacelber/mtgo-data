"""Rule evaluation, evidence and input handling on independent examples."""
import pytest

from mtgmeta.classifier import NO_SIDEBOARD_REASON, classify_counts, evaluate_matches
from mtgmeta.melee.classification import _adapt_decklist
from mtgmeta.rules import ArchetypeDefinition, CardCondition, ClassificationRule, RuleSet


def test_failed_conditions_do_not_hide_later_matches_or_truncate_successful_evidence():
    rules = (
        ClassificationRule("insufficient-main", 40, None, (CardCondition("A", "main", min_count=3), CardCondition("B", "side"))),
        ClassificationRule("two-conditions", 30, None, (CardCondition("A", "main", min_count=2), CardCondition("B", "side", exact_count=1))),
        ClassificationRule("forbidden-side", 20, None, (CardCondition("B", "side", min_count=None, max_count=0),)),
        ClassificationRule("combined-zones", 10, None, (CardCondition("A", "any", exact_count=3),)),
    )
    rule_set = RuleSet("1.1.0", "synthetic", (ArchetypeDefinition("a", "A", 1, (), rules),))
    matches = evaluate_matches(rule_set, {"A": 2}, {"A": 1, "B": 1})
    assert [item.rule_id for item in matches] == ["two-conditions", "combined-zones"]
    assert [(item.card, item.zone, item.actual_count) for item in matches[0].evidence] == [("A", "main", 2), ("B", "side", 1)]
    assert matches[1].evidence[0].actual_count == 3


@pytest.mark.parametrize("format_id", ["standard", "modern", "pioneer", "pauper"])
def test_no_sideboard_policy_precedes_rule_matching_for_every_format(format_id):
    rule = ClassificationRule("core", 10, None, (CardCondition("Core", "main"),))
    rules = RuleSet("1.1.0", format_id, (ArchetypeDefinition("parent", "Parent", 10, (), (rule,)),))
    main = {"Core": 4, "Plains": 56}
    result = classify_counts(rules, main, {})
    assert result.status == "unknown"
    assert result.archetype_id is None
    assert result.matched_rules == ()
    assert result.errors == (NO_SIDEBOARD_REASON,)
    assert main == {"Core": 4, "Plains": 56}
    # The Owner specified exactly 60/0. A nonempty short sideboard and a
    # different main-deck size are not rejected by this policy alone.
    for other_main, side in [(main, {"Plains": 15}), (main, {"Plains": 4}),
                             ({"Core": 4, "Plains": 57}, {})]:
        assert classify_counts(rules, other_main, side).archetype_id == "parent"


def test_melee_split_card_adapter_contract() -> None:
    adapted, errors = _adapt_decklist(
        {
            "cards": [
                {"name": "Dead // Gone", "quantity": 2, "section": "main"},
                {"name": "Fire // Ice", "quantity": 3, "section": "main"},
                {"name": "Wear // Tear", "quantity": 1, "section": "main"},
                {"name": "SP//dr", "quantity": 1, "section": "sideboard"},
            ]
        }
    )

    assert errors == ()
    assert adapted == {
        "main_deck": [
            {"name": "Dead/Gone", "qty": 2},
            {"name": "Fire/Ice", "qty": 3},
            {"name": "Wear/Tear", "qty": 1},
        ],
        "sideboard": [{"name": "SP//dr", "qty": 1}],
    }


@pytest.mark.parametrize("reverse", [False, True])
def test_priority_and_conflict_are_independent_of_rule_order(reverse):
    def parent(name, priority):
        rule = ClassificationRule(name, priority, None, (CardCondition("Core"),))
        return ArchetypeDefinition(name, name, 1, (), (rule,))

    def resolve(priority):
        parents = (parent("one", 10), parent("two", priority))
        rules = RuleSet("1.1.0", "synthetic", parents[::-1] if reverse else parents)
        return classify_counts(rules, {"Core": 1}, {})

    selected = resolve(5)
    assert selected.archetype_id == "one"
    assert [m.rule_id for m in selected.overridden_matches] == ["two"]
    tied = resolve(10)
    assert tied.status == "conflict"
    assert {m.rule_id for m in tied.conflict_matches} == {"one", "two"}
