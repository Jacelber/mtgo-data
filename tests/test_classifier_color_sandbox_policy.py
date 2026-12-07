"""Protection against specific failures found by the full-corpus review."""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from classifier_color_sandbox_policy import propose, apply_registered_names
import classifier_color_sandbox_observer as observer

REGISTRY = json.loads((ROOT / 'src/mtgmeta/color_policy/families.json').read_text())


def row(parent, colors, main=None, subtype=None, fmt='modern'):
    return {
        'format': fmt,
        'identity': {'parent_id': parent, 'subtype_id': subtype,
                     'parent_chinese': '原名', 'parent_english': 'Original',
                     'subtype_chinese': '原子类' if subtype else None,
                     'subtype_english': 'Original child' if subtype else None},
        'counts': [main or {}, {}],
        'observed': {'colors': colors, 'ordinary_colors': colors,
                     'source_colors': colors, 'missing': [], 'unresolved': []},
    }


def test_same_colors_do_not_replace_necro_strategy_children():
    for subtype in ['golgari', 'cosmogoyf']:
        result = propose(row('necrodominance', 'BG', subtype=subtype), REGISTRY)
        assert result['candidate']['subtype_id'] == subtype
    result = propose(row('necrodominance', 'UBG', subtype='golgari'), REGISTRY)
    assert result['candidate']['subtype_id'] == 'sultai'


def test_electro_route_does_not_require_persist_or_depend_on_source_identity():
    r = row('living-end', 'BR', {'Living End': 3, 'Electrodominance': 4}, 'rakdos')
    first = propose(r, REGISTRY)
    assert (first['candidate']['parent_id'], first['candidate']['subtype_id']) == ('electro-living-end', 'rakdos')
    r.update(record_id='unrelated', player='different', event_id='different')
    assert propose(r, REGISTRY) == first
    del r['counts'][0]['Electrodominance']
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'living-end'


def test_no_invented_branch_and_no_color_split_for_unsplit_family():
    r = row('affinity', 'WUBRG')
    result = propose(r, REGISTRY)
    assert result['candidate']['subtype_id'] is None
    assert result['review_checks']
    r = row('golgari-yawgmoth', 'WUBRG')
    assert propose(r, REGISTRY)['candidate']['subtype_id'] is None


def test_unsplit_yawgmoth_preserves_the_current_approved_english_name():
    r = row('golgari-yawgmoth', 'BG')
    r['identity'].update(parent_english='Yawgmoth Combo', parent_chinese='约哥')
    candidate = propose(r, REGISTRY)['candidate']
    assert candidate['english'] == candidate['parent_english'] == 'Yawgmoth Combo'
    assert candidate['subtype_id'] is None


def test_rhinos_binding_alone_is_not_domain_engine():
    r = row('rhinos', 'WURG', {'Crashing Footfalls': 4, 'Leyline Binding': 4}, 'domain')
    assert propose(r, REGISTRY)['candidate']['subtype_id'] == 'four-color'
    r['counts'][0].update({'Scion of Draco': 4, 'Leyline of the Guildpact': 4})
    assert propose(r, REGISTRY)['candidate']['subtype_id'] == 'domain'


def test_explicit_numeric_color_names_do_not_rename_unrelated_proper_names():
    identity = dict(parent_id='example', subtype_id=None,
                    english='Five-Color Example', parent_english='Four-Color Example')
    apply_registered_names(identity, 'modern', REGISTRY)
    assert identity['english'] == '5-Color Example'
    assert identity['parent_english'] == '4-Color Example'
    identity.update(english='Four Horsemen', parent_english='Four Horsemen')
    apply_registered_names(identity, 'legacy', REGISTRY)
    assert identity['english'] == identity['parent_english'] == 'Four Horsemen'


def test_reviewed_use_exception_is_content_scoped_and_independent_black_survives():
    observer.configure(ROOT)
    fixture = json.loads((ROOT / 'tests/fixtures/classifier_color_mill_exception.json').read_text())
    r = row('dimir-mill', 'WU')
    r['counts'] = fixture['counts']
    observed = observer.observe(r)
    assert observed['colors'] == observed['internal_colors'] == 'WU'
    r.update(record_id='different-source', player='someone-else')
    assert observer.observe(r)['colors'] == 'WU'
    changed = copy.deepcopy(r)
    changed['counts'][1]['Thoughtseize'] = 1
    assert 'B' in observer.observe(changed)['colors']


def test_ephemerate_artifact_exception_is_not_a_shared_source_rule():
    observer.configure(ROOT)
    r = row('ephemerate', 'U', fmt='pauper', main={'Island': 12, "Bender's Waterskin": 4})
    r['counts'][1] = {'Weather the Storm': 2, 'Crypt Incursion': 2}
    assert observer.observe(r)['colors'] == 'BG'
    r['identity']['parent_id'] = 'mono-blue-terror'
    assert observer.observe(r)['colors'] == 'C'


def test_turbo_fog_needs_a_full_blue_sideboard_package_and_ten_gate_sources():
    main = {'Tangle': 3, 'Crypt Rats': 3, 'Heap Gate': 4, 'Black Dragon Gate': 3, 'Manor Gate': 3}
    deck = row('turbo-fog', 'UBG', main, fmt='pauper')
    deck['observed']['ordinary_colors'] = 'BG'
    deck['counts'][1]['Hydroblast'] = 4
    resolved = propose(deck, REGISTRY)['candidate']
    assert (resolved['subtype_id'], resolved['indicator']) == ('sultai', 'UBG')

    for zone, card, count in [(0, 'Heap Gate', 3), (1, 'Hydroblast', 3)]:
        limited = copy.deepcopy(deck)
        limited['counts'][zone][card] = count
        assert propose(limited, REGISTRY)['candidate']['subtype_id'] == 'golgari'

    deck['observed']['ordinary_colors'] = 'UG'
    assert propose(deck, REGISTRY)['candidate']['subtype_id'] == 'simic'
    deck['identity']['parent_id'] = 'mono-blue-terror'
    assert propose(deck, REGISTRY)['candidate']['parent_id'] == 'mono-blue-terror'
    assert propose(deck, REGISTRY)['candidate']['subtype_id'] is None


def test_delirium_engine_has_one_boundary_across_weeks_and_preserves_shadow():
    core = {'Nethergoyf': 4, 'Moonshadow': 4, 'Dark Matter Manipulator': 4,
            "Detective's Phoenix": 4, 'Psychic Frog': 3}
    r = row('grixis-tempo', 'UBR', core)
    for event in ('W45', 'W46', 'future'):
        r.update(event_id=event, player=event, record_id=event)
        assert propose(r, REGISTRY)['candidate']['subtype_id'] == 'grixis'
    r['identity']['parent_id'] = 'deaths-shadow'
    core["Death's Shadow"] = 4
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'deaths-shadow'
    core["Death's Shadow"] = 1
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'rakdos-delirium'
    # A handful of shared cards is not the reviewed full graveyard engine.
    r = row('grixis-tempo', 'UBR', {n: 1 for n in core})
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'grixis-tempo'


def test_affinity_casting_support_remains_family_scoped():
    observer.configure(ROOT)
    main = {'Island': 12, 'Counterspell': 4, 'Mox Opal': 4, 'Memnite': 4, 'Ornithopter': 4}
    r = row('affinity', 'U', main)
    r['counts'][1] = {'Portable Hole': 2}
    assert observer.observe(r)['colors'] == 'WU'
    r['identity']['parent_id'] = 'mono-blue-erayo'
    assert observer.observe(r)['colors'] == 'U'


def test_erayo_main_plan_precedes_cutter_but_sideboard_does_not():
    r = row('steel-cutter', 'UR', {n: 4 for n in (
        'Erayo, Soratami Ascendant', 'Emry, Lurker of the Loch',
        'Tamiyo, Inquisitive Student', 'Mox Opal', 'Mox Amber', "Mishra's Bauble",
        'Cori-Steel Cutter')})
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'erayo'
    del r['counts'][0]['Erayo, Soratami Ascendant']
    r['counts'][1]['Erayo, Soratami Ascendant'] = 2
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'steel-cutter'


def test_esper_lesson_exception_keeps_red_evidence_and_rejects_other_red_uses():
    observer.configure(ROOT)
    r = json.loads((ROOT / 'tests/fixtures/classifier_color_r02_lesson_toolbox.json').read_text())
    r['observed'] = observer.observe(r)
    assert r['observed']['colors'] == 'WUBR'
    result = propose(r, REGISTRY)
    assert result['candidate']['indicator'] == 'WUB'
    assert result['candidate']['subtype_id'] is None
    assert not result['review_checks']
    assert r['observed']['colors'] == 'WUBR'

    for zone, card in [(0, 'Lightning Bolt'), (1, 'Blood Moon'), (0, 'Price of Freedom')]:
        changed = copy.deepcopy(r)
        changed['counts'][zone][card] = 1
        changed['observed'] = observer.observe(changed)
        result = propose(changed, REGISTRY)
        assert result['review_checks'], (zone, card)
        assert not any('R02确认' in reason for reason in result['reasons'])

    changed = copy.deepcopy(r)
    changed['identity']['parent_id'] = 'grixis-goryos'
    assert not any('R02确认' in reason for reason in propose(changed, REGISTRY)['reasons'])


def test_naya_delirium_core_precedes_offense_without_requiring_inti_or_four_ofs():
    core = {n: 3 for n in ('Patchwork Beastie', 'Wildfire Wickerfolk',
                          'Fear of Missing Out', 'Break Out', 'Practiced Offense')}
    r = row('selesnya-offense', 'WRG', core, fmt='standard')
    for inti in (0, 1, 2):
        core['Inti, Seneschal of the Sun'] = inti
        assert propose(r, REGISTRY)['candidate']['parent_id'] == 'naya-delirium'
    r['observed']['colors'] = 'RG'
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'selesnya-offense'
    r['observed']['colors'] = 'WRG'
    del core['Wildfire Wickerfolk']
    core.update({'Heartwood Crafter': 4, 'Brightglass Gearhulk': 4})
    assert propose(r, REGISTRY)['candidate']['parent_id'] == 'selesnya-offense'


def test_legacy_green_elves_keep_parent_and_golgari_child_keeps_black_indicator():
    green = propose(row('elves', 'G', fmt='legacy'), REGISTRY)['candidate']
    black = propose(row('elves', 'BG', subtype='golgari', fmt='legacy'), REGISTRY)['candidate']
    assert (green['subtype_id'], green['chinese'], green['indicator']) == (None, '妖精', 'G')
    assert (black['subtype_id'], black['indicator']) == ('golgari', 'BG')
    # Adding registered branches must not open a generic color-name generator.
    extra = propose(row('elves', 'WUBRG', fmt='legacy'), REGISTRY)
    assert extra['review_checks']
    assert extra['candidate']['subtype_id'] is None
