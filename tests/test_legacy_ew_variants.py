from pathlib import Path

import pytest

from mtgmeta.config import load_rule_set

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rules():
    return load_rule_set(ROOT / "my_archetypes/legacy.yaml")


@pytest.mark.parametrize(
    "extra,subtype",
    [
        ({"Plateau": 1}, "colorless"),
        ({"Plateau": 1, "Lightning Bolt": 4, "Swords to Plowshares": 4}, "boros"),
        ({"Lightning Bolt": 4, "Swords to Plowshares": 4}, "multicolor"),
        ({"Boseiju, Who Endures": 1}, "colorless"),
        ({"Boseiju, Who Endures": 1, "Forest": 1}, "mono-green"),
    ],
)
def test_tron_subtypes_require_a_paid_plan_and_dedicated_sources(rules, extra, subtype):
    from mtgmeta.classifier_cards import use_card_facts
    from mtgmeta.legacy_policy.tron import audit_subtype

    main = {
        "Planar Nexus": 4,
        "Urza's Tower": 4,
        "Grim Monolith": 4,
        "Karn, the Great Creator": 4,
        "The One Ring": 4,
        "Kozilek's Command": 4,
    }
    with use_card_facts(rules.facts):
        result = audit_subtype(rules, "tron", {**main, **extra}, {})
    assert result["subtype"] == subtype
    assert not result["issues"]


def test_generic_rainbow_payment_does_not_change_deck_color(rules):
    from mtgmeta.classifier_cards import use_card_facts
    from mtgmeta.legacy_policy.colors import audit

    with use_card_facts(rules.facts):
        for added, expected in [({}, "U"), ({"Swamp": 1}, "UB")]:
            result = audit(
                {
                    "main": {
                        "Island": 3,
                        "Brainstorm": 4,
                        "Lotus Petal": 4,
                        "Thoughtseize": 4,
                        **added,
                    },
                    "side": {},
                    "candidate": {"parent": "dimir-tempo"},
                }
            )
            assert result["colors"] == expected
            assert not result["issues"]
