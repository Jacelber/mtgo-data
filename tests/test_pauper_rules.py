from __future__ import annotations

from pathlib import Path

import yaml

from mtgmeta.config import load_rule_set


ROOT = Path(__file__).resolve().parents[1]
NAMES_PATH = ROOT / "configs" / "mtgo_archetype_names.yaml"


def test_pauper_output_names_cover_current_parents_and_subtypes():
    rules = load_rule_set(ROOT / "my_archetypes" / "pauper.yaml")
    named_outputs = {
        (row["parent_id"], row.get("subtype_id"))
        for row in yaml.safe_load(NAMES_PATH.read_text())["names"]
        if row.get("format") == "pauper"
    }
    for archetype in rules.archetypes:
        assert (archetype.id, None) in named_outputs
        for subtype in archetype.subtypes:
            assert (archetype.id, subtype.id) in named_outputs
