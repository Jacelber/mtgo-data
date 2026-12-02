"""R07's direct parent members preserve totals without a fabricated subtype."""
from dataclasses import replace

from melee_synthetic import source_fixture, derived, RULES
from mtgmeta.config import parse_rule_text
from mtgmeta.mtgo.stats import aggregate, _classify_identity
from mtgmeta.mtgo.matchup import build_matchup_hierarchy


def parent_rules(text):
    rules = parse_rule_text(text)
    return replace(rules, archetypes=tuple(replace(p, allow_parent_members=True, rules=tuple(replace(r, subtype_id=None) if r.id == 'blue' else r for r in p.rules)) for p in rules.archetypes))


def test_direct_parent_and_child_keep_mtgo_counts_and_leaf_identity():
    rules = parent_rules(RULES)
    deck = {'main_deck': [{'name': 'Island', 'qty': 60}], 'sideboard': [{'name': 'Plains', 'qty': 15}]}
    assert _classify_identity(deck, rules)[0:3:2] == ('alpha', None)
    records = [dict(archetype_id='alpha', archetype='Alpha', subtype_id=sid,
                    subtype=name, is_high_score=high, is_top8=top,
                    swiss_score=points, rounds=3)
               for sid, name, high, top, points in [(None, None, True, True, 9), ('red', 'Red', False, False, 3)]]
    result = aggregate(records, include_archetype_ids=True, rules=rules)
    row = result['archetypes'][0]
    assert row['count'] == 2
    assert row['direct_members'] == dict(count=1, high_score_count=1, top8_count=1)
    assert sum(child['count'] for child in row['subtypes']) + row['direct_members']['count'] == 2
    assert row['avg_points_per_round'] == 2
    hierarchy = build_matchup_hierarchy(rules)
    assert {leaf['id'] for leaf in hierarchy['leaves']} == {'alpha', 'alpha/blue', 'alpha/red'}
    assert hierarchy['parents'][0]['subtype_ids'] == ['alpha/blue', 'alpha/red']
    # A missing selection outside the explicit exception still fails.
    import pytest
    from mtgmeta.mtgo.stats import MTGOStatisticsError
    with pytest.raises(MTGOStatisticsError, match='no selected subtype'):
        _classify_identity(deck, replace(rules, archetypes=tuple(replace(p, allow_parent_members=False) for p in rules.archetypes)))


def test_direct_members_preserve_melee_counts_and_all_matchups(tmp_path, monkeypatch):
    import melee_synthetic
    monkeypatch.setattr(melee_synthetic, 'parse_rule_text', parent_rules)
    _, event, path, _ = source_fixture(tmp_path)
    classification, ledger, statistics, matchup = derived(tmp_path, event, path,
        rule_text=RULES)
    assert classification['summary']['residual_subtype_violations'] == 0
    row = next(a for a in statistics['overview']['scopes']['day1']['archetypes'] if a['archetype_id'] == 'alpha')
    assert row['deck_count'] == 2
    assert row['direct_members']['deck_count'] == 1
    assert sum(c['deck_count'] for c in row['subtypes']) == 1
    assert row['direct_members']['match_record']['all_matches']['literal_record']['wins'] == 1
    assert matchup['scopes']['all_constructed']['included_match_count'] == 2
    assert any(leaf['id'] == 'alpha' and leaf['subtype_id'] is None for leaf in matchup['hierarchy']['leaves'])
