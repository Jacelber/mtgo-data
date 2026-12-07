"""Owner-confirmed runtime boundaries, independent of sandbox replay output."""

import json
from pathlib import Path

from mtgmeta.classifier import classify_deck, classifier_digest
from mtgmeta.config import load_rule_set

ROOT = Path(__file__).resolve().parents[1]


def test_confirmed_s_decisions_and_new_weekly_families_use_actual_entry():
    fixture = json.loads(
        (ROOT / "tests/fixtures/classifier_color_s_confirmed.json").read_text()
    )
    rules = {
        fmt: load_rule_set(ROOT / "my_archetypes" / (fmt + ".yaml"))
        for fmt in {"modern", "legacy"}
    }
    for case in fixture["cases"]:
        result = classify_deck(rules[case["format"]], case["deck"])
        assert result.status == "classified", (case["record_id"], result.errors)
        assert [result.archetype_id, result.subtype_id] == case["expected"], case[
            "record_id"
        ]
        assert all(
            m.archetype_id == result.archetype_id and m.subtype_id == result.subtype_id
            for m in result.top_priority_matches
        )
        if case["decision"] == "S05" and case["expected"][0] == "hogaak":
            assert "R" in result.identity_diagnostics["observation"]["internal_colors"]
        # Classification never reads review membership, rank, or player identity.
        moved = dict(
            case["deck"], player="different player", event_id="different event"
        )
        again = classify_deck(rules[case["format"]], moved)
        assert (again.archetype_id, again.subtype_id) == (
            result.archetype_id,
            result.subtype_id,
        )


def test_hogaak_tempo_boundary_does_not_steal_altar_bridge_graveyard_plan():
    from mtgmeta.classifier import classify_counts, identity_review_payload
    from mtgmeta.deck import deck_to_counts
    from mtgmeta.weekly_review import _classification, _priority_reasons
    from mtgmeta.melee.classification import _classification_record

    fixture = json.loads(
        (ROOT / "tests/fixtures/classifier_color_s_confirmed.json").read_text()
    )
    case = next(
        c
        for c in fixture["cases"]
        if c["decision"] == "S05" and c["expected"][0] == "dimir-hogaak"
    )
    rules = load_rule_set(ROOT / "my_archetypes/legacy.yaml")
    main, side = deck_to_counts(case["deck"])
    result = classify_counts(rules, main, side)
    assert (result.archetype_id, result.subtype_id) == ("dimir-hogaak", "dimir")
    control = classify_counts(
        rules, {**main, "Altar of Dementia": 4, "Bridge from Below": 4}, side
    )
    assert control.archetype_id == "hogaak"
    evidence = identity_review_payload(result)
    assert evidence["colors"] == "UB"
    assert _classification(result)["identity_review"] == evidence
    assert (
        _classification_record("test-player", result, case["deck"])["identity_review"]
        == evidence
    )
    assert all(
        check in _priority_reasons(control)
        for check in control.identity_diagnostics["review_checks"]
    )


def test_unified_digest_binds_recognition_and_policy_and_outputs():
    from dataclasses import replace

    rules = load_rule_set(ROOT / "my_archetypes/modern.yaml")
    assert classifier_digest(rules) != classifier_digest(rules.color_context.base)
    changed = replace(
        rules.color_context.base, archetypes=rules.color_context.base.archetypes[1:]
    )
    assert classifier_digest(changed) != classifier_digest(rules.color_context.base)
    assert rules.color_context.identities["shape-anew", "mono-blue"]["indicator"] == "U"
