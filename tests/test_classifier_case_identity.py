"""Case changes cannot alter a physical card, its zone, or a rule threshold."""
from copy import deepcopy
from dataclasses import asdict, replace
import gzip
import json
from pathlib import Path

import pytest

from mtgmeta.classifier import classify_deck, classifier_digest
from mtgmeta.classifier_cards import card_facts, classifier_card_name, read_card_facts, resolve_card_name
from mtgmeta.classifier_fact_builder import build
from mtgmeta.classifier_preparation import require_facts
from mtgmeta.config import load_rule_set
from mtgmeta.deck import deck_to_counts
from mtgmeta.melee.classification import build_classification_overlay
from mtgmeta.reports import build_classification_reports
from mtgmeta.rules import ArchetypeDefinition, CardCondition, ClassificationRule, RuleSet

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = [str, str.lower, str.upper, str.swapcase]


def deck(main, side=()):
    return {'main_deck': [{'name': n, 'qty': q} for n, q in main],
            'sideboard': [{'name': n, 'qty': q} for n, q in side]}


def single_rule(fmt, condition):
    rule = ClassificationRule('threshold', 1, None, (condition,))
    return RuleSet('1.1.0', fmt, (ArchetypeDefinition('example', 'Example', 1, (), (rule,)),))


def source_results(rules, value):
    """Exercise both production report entry points, not only count helpers."""
    before = deepcopy(value)
    reports = build_classification_reports([('case.json', {'players': [value]})], rules)
    event = {'metadata': {'source': 'melee', 'event_id': '1', 'constructed_format': rules.format},
             'participants': [{'id': '1'}], 'decklists': [{'participant_id': '1',
             'status': 'submitted', 'game_format': rules.format, 'cards': [
                 {'name': c['name'], 'quantity': c['qty'], 'section': section}
                 for zone, section in [('main_deck', 'main'), ('sideboard', 'sideboard')]
                 for c in value[zone]]}]}
    original = deepcopy(event)
    overlay = build_classification_overlay(event, rules, event_path='case.json',
        event_sha256='a'*64, rule_path='rules.yaml', rule_sha256='b'*64)
    assert event == original and value == before
    return reports, overlay


@pytest.mark.parametrize('variant', VARIANTS)
def test_standard_main_threshold_and_source_entrypoints(variant):
    rules = single_rule('standard', CardCondition('Tablet of Discovery', 'main', min_count=2))
    core = [('Island', 1)]
    canonical = deck(core + [('Tablet of Discovery', 2)])
    mixed = deck([(variant(n), q) for n, q in core] +
                 [('Tablet of Discovery', 1), (variant('tablet of discovery'), 1)])
    result = classify_deck(rules, mixed)
    assert result.archetype_id == 'example'
    assert asdict(result) == asdict(classify_deck(rules, canonical))
    assert source_results(rules, mixed) == source_results(rules, canonical)
    assert deck_to_counts(mixed)[0]['Tablet of Discovery'] == 2
    for failed in [deck(core + [(variant('Tablet of Discovery'), 1)]),
                   deck(core + [('Tablet of Discovery', 1)], [(variant('Tablet of Discovery'), 1)]),
                   deck(core + [('Tablet of Discovery', 1), ('Tablet of the Guilds', 1)])]:
        assert 'threshold' not in {m.rule_id for m in classify_deck(rules, failed).matched_rules}


@pytest.mark.parametrize('variant', VARIANTS)
def test_legacy_exclusion_keeps_zone_and_other_rules_separate(variant):
    rules = single_rule('legacy', CardCondition('Seasoned Dungeoneer', 'main', min_count=None, exact_count=0))
    core = [('Island', 1)]
    blocked = deck(core + [(variant('Seasoned Dungeoneer'), 1)])
    canonical = deck(core + [('Seasoned Dungeoneer', 1)])
    result = classify_deck(rules, blocked)
    assert 'threshold' not in {m.rule_id for m in result.matched_rules}
    assert asdict(result) == asdict(classify_deck(rules, canonical))
    assert source_results(rules, blocked) == source_results(rules, canonical)
    side_only = classify_deck(rules, deck(core, [(variant('Seasoned Dungeoneer'), 1)]))
    assert 'threshold' in {m.rule_id for m in side_only.matched_rules}


@pytest.mark.parametrize('variant', VARIANTS)
def test_registered_names_aliases_and_complete_pairs_keep_canonical_display(variant):
    facts = card_facts()
    for name, key in facts.names.items():
        assert resolve_card_name(variant(name), facts) == key
    for pair, keys in facts.face_pairs.items():
        if len(keys) == 1:
            canonical = ' / '.join(pair)
            assert resolve_card_name(variant(canonical), facts) == resolve_card_name(canonical, facts)
    require_facts([variant('Tablet of Discovery'), variant('Seasoned Dungeoneer')], facts)
    unknown = variant('No Such Card // Unrelated Face')
    assert classifier_card_name(unknown) == unknown
    with pytest.raises(ValueError, match='incomplete'):
        require_facts([unknown], facts)


def test_case_collisions_fail_closed_even_for_exact_spelling(tmp_path):
    facts = replace(card_facts(), names={'Collision': 'entity-a', 'COLLISION': 'entity-b'})
    for spelling in ['Collision', 'COLLISION', 'collision']:
        with pytest.raises(ValueError, match='ambiguous case-insensitive'):
            resolve_card_name(spelling, facts)
    payload = json.loads((ROOT / 'src/mtgmeta/data/classifier_card_facts.json').read_bytes())
    payload['cards'] = payload['cards'][:2]
    payload['cards'][0]['names'].append('Collision')
    payload['cards'][1]['names'].append('COLLISION')
    path = tmp_path / 'facts.json'
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match='ambiguous case-insensitive'):
        read_card_facts(path)
    pair = ('Face A', 'Face B')
    ambiguous = replace(card_facts(), face_pairs={pair: frozenset({'a'}),
                        ('FACE A', 'FACE B'): frozenset({'b'})})
    assert resolve_card_name('face a / face b', ambiguous) == 'face a / face b'


def test_offline_fact_builder_case_selection_preserves_stored_names(tmp_path):
    card = {'name': 'Front // Back', 'oracle_id': 'one', 'layout': 'adventure',
            'games': ['mtgo'], 'card_faces': [
                {'name': 'Front', 'type_line': 'Creature'}, {'name': 'Back', 'type_line': 'Sorcery'}]}
    path = tmp_path / 'oracle.jsonl.gz'
    with gzip.open(path, 'wt') as stream:
        stream.write(json.dumps(card)+'\n')
    expected = build(path, ['Front'], 'test://fixed')
    for name in ['front', 'FRONT', 'fRoNt / bAcK', 'FRONT//BACK']:
        assert build(path, [name], 'test://fixed') == expected
    other = {'name': 'FRONT', 'oracle_id': 'two', 'layout': 'normal', 'type_line': 'Creature'}
    with gzip.open(path, 'at') as stream:
        stream.write(json.dumps(other)+'\n')
    with pytest.raises(ValueError, match='unresolved or ambiguous'):
        build(path, ['Front'], 'test://fixed')


def test_case_contract_invalidates_classifier_digest(monkeypatch):
    import mtgmeta.classifier as classifier
    rules = load_rule_set(ROOT / 'my_archetypes/standard.yaml')
    current = classifier_digest(rules)
    monkeypatch.setattr(classifier, 'IDENTITY_CONTRACT_VERSION', '1.1.0')
    assert classifier_digest(rules) != current


def test_rule_spelling_and_combined_conditions_use_same_identity():
    from mtgmeta.classifier import classify_counts
    from test_classifier_shared_semantics import family
    rules = family(colors=(), core=(CardCondition('TABLET OF DISCOVERY', 'main', min_count=2),))
    assert classify_counts(rules, {'Tablet of Discovery': 1, 'tablet of discovery': 1}, {}).status == 'classified'
    assert classify_counts(rules, {'Tablet of Discovery': 1}, {'tablet of discovery': 1}).status == 'unknown'
    combined = family(colors=(), core=(CardCondition('', 'main', min_count=2,
        cards=('TABLET OF DISCOVERY', 'tablet of discovery')),))
    assert classify_counts(combined, {'Tablet of Discovery': 1}, {}).status == 'unknown'
    assert classify_counts(combined, {'Tablet of Discovery': 2}, {}).status == 'classified'


def test_preparation_accepts_case_variants_from_retained_source_without_network(tmp_path):
    from mtgmeta.classifier_preparation import prepare_repository_facts
    from test_classifier_preparation import setup_root, new_card, source_file
    root, _ = setup_root(tmp_path)
    event_path = root / 'data/standard/mtgo/events/1.json'
    event = json.loads(event_path.read_bytes())
    for zone in ['main_deck', 'sideboard']:
        for card in event['players'][0][zone]:
            card['name'] = card['name'].swapcase()
    event_path.write_text(json.dumps(event))
    retained = event_path.read_bytes()
    def offline(url):
        raise AssertionError('Must not request network: '+url)
    result = prepare_repository_facts(root, ['standard'],
        oracle_gzip=source_file(tmp_path, [new_card()]), refresh=False, download=offline)
    assert result['requests'] == 0
    assert event_path.read_bytes() == retained
    rules = load_rule_set(root / 'my_archetypes/standard.yaml')
    assert classify_deck(rules, event['players'][0]).status == 'classified'


def test_shared_statistics_comparison_preserves_display_and_input(monkeypatch):
    from mtgmeta.mtgo import stats
    value = deck([('Tablet of Discovery', 1), ('TABLET OF DISCOVERY', 1)], [('tablet of discovery', 1)])
    original = deepcopy(value)
    assert stats.deck_vector(value) == {'Tablet of Discovery': 2}
    assert value == original
    # Display is a separate source-preserving path, not a folded lookup key.
    assert stats.record_to_deck_display(value)['main_deck'] == sorted(original['main_deck'], key=lambda c: c['name'])
    current = stats.construction_digest()
    monkeypatch.setattr(stats, 'IDENTITY_CONTRACT_VERSION', '1.1.0')
    assert stats.construction_digest() != current
