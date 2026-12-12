import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from classifier_color_sandbox_policy import apply_registered_names
import classifier_color_sandbox_observer as observer

REGISTRY = {}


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


def test_explicit_numeric_color_names_do_not_rename_unrelated_proper_names():
    identity = dict(parent_id='example', subtype_id=None,
                    english='Five-Color Example', parent_english='Four-Color Example')
    apply_registered_names(identity, 'modern', REGISTRY)
    assert identity['english'] == '5-Color Example'
    assert identity['parent_english'] == '4-Color Example'
    identity.update(english='Four Horsemen', parent_english='Four Horsemen')
    apply_registered_names(identity, 'legacy', REGISTRY)
    assert identity['english'] == identity['parent_english'] == 'Four Horsemen'


def test_ephemerate_artifact_exception_is_not_a_shared_source_rule():
    observer.configure(ROOT)
    r = row('ephemerate', 'U', fmt='pauper', main={'Island': 12, "Bender's Waterskin": 4})
    r['counts'][1] = {'Weather the Storm': 2, 'Crypt Incursion': 2}
    assert observer.observe(r)['colors'] == 'BG'
    r['identity']['parent_id'] = 'mono-blue-terror'
    assert observer.observe(r)['colors'] == 'C'


def test_affinity_casting_support_remains_family_scoped():
    observer.configure(ROOT)
    main = {'Island': 12, 'Counterspell': 4, 'Mox Opal': 4, 'Memnite': 4, 'Ornithopter': 4}
    r = row('affinity', 'U', main)
    r['counts'][1] = {'Portable Hole': 2}
    assert observer.observe(r)['colors'] == 'WU'
    r['identity']['parent_id'] = 'mono-blue-erayo'
    assert observer.observe(r)['colors'] == 'U'
