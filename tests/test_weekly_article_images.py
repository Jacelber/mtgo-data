from types import SimpleNamespace

import pytest

from tools.weekly_article_images import formats_for, verify_tables


def test_use_only_the_planned_mtgo_scope():
    def item(name):
        return SimpleNamespace(id=name, public=True, state="executable",
                               mtgo=SimpleNamespace(capabilities=["weekly_top8"]))

    registry = SimpleNamespace(formats=[item("modern"), item("legacy")])
    plan = {"mtgo_formats": ["modern"], "melee": [{"format": "legacy"}]}
    assert formats_for(plan, registry) == ["modern"]
    for invalid in ([], ["modern", "modern"], ["unpublished"]):
        with pytest.raises(ValueError):
            formats_for({"mtgo_formats": invalid}, registry)


def test_private_tables_must_match_admitted_sources_and_public_placements():
    period = {"start": "2026-12-07", "end": "2026-12-13"}
    binding = {"source": "mtgo", "format": "modern", "classifier_digest": "accepted"}
    stats = dict(binding, period=period, total_high_score=12, total_top8=7)
    ranks = [{"rank": n, "identity": {"parent_id": "family", "subtype_id": str(n)}}
             for n in range(1, 8)] + [{"rank": 8, "identity": None}]
    current = dict(binding, week=period, events=[{"event_id": "10", "placements": ranks}])
    sources = {"data/modern/10.json": "abc"}
    placements = [{"rank": n, "identity": ["family", None]} for n in range(1, 8)]
    placements.append({"rank": 8, "identity": None})
    data = dict(binding, input_sha256=sources, totals=[[12, 7]], current_period=list(period.values()),
                draft_note="", group_by="parent", events=[{"event_id": "10", "placements": placements}])
    verify_tables(data, current, stats, sources)
    with pytest.raises(ValueError, match="inputs"):
        verify_tables(data, current, stats, {"data/modern/11.json": "abc"})
    with pytest.raises(ValueError, match="statistics"):
        verify_tables(data, current, dict(stats, classifier_digest="stale"), sources)
    placements[0]["identity"] = ["other", None]
    with pytest.raises(ValueError, match="ranks"):
        verify_tables(data, current, stats, sources)
