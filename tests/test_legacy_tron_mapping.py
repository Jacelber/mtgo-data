from pathlib import Path

import pytest

from mtgmeta.config import load_rule_set

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rules():
    return load_rule_set(ROOT / "my_archetypes/legacy.yaml")


def test_reviewed_artifact_tools_do_not_hide_a_colored_spell_plan(rules):
    from mtgmeta.legacy_policy.nexus_colors import audit_color
    main = {
        "Planar Nexus": 4, "Urza's Tower": 4, "Urza's Mine": 2,
        "Urza's Power Plant": 2, "Karn, the Great Creator": 4,
        "Grim Monolith": 4, "The One Ring": 4, "Kozilek's Command": 4,
        "Lich's Relic": 1, "Portable Hole": 1, "Perilous Snare": 1, "Mishra's Research Desk": 1,
    }
    tools = audit_color(rules, "colorless-tron", main, {"Mindbreak Trap": 2})
    assert tools["subtype"] == "colorless" and not tools["issues"]
    assert set(tools["excluded"]) >= {"Lich's Relic", "Portable Hole", "Mindbreak Trap"}
    colored = audit_color(rules, "colorless-tron", {**main, "Thoughtseize": 4}, {})
    assert colored["subtype"] != "colorless"
