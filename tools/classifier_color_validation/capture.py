"""Capture current accepted inputs without changing repository data."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import yaml

import argparse
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--output-dir', type=Path, required=True)
args = parser.parse_args()
ROOT = args.source_root.resolve()
OUT = args.output_dir.resolve()
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'src'))
from mtgmeta.weekly_review import build_mtgo_weekly_review, build_melee_review
from mtgmeta.classifier_impact import _melee_decks
from mtgmeta.deck import deck_to_counts
from mtgmeta.classifier_cards import repository_card_facts

def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2))

def enrich(row, deck):
    row['deck'] = deck
    row['counts'] = deck_to_counts(deck)
    row['classification_status'] = row['classification']['status']
    row['input_key'] = hashlib.sha256(json.dumps(row['counts'], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return row

acceptances = yaml.safe_load((ROOT / 'configs/mtgo_weekly_review_completions.yaml').read_text())
summary = {'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), 'week': '2026-W48', 'formats': {}}
for fmt in ['modern', 'standard', 'pioneer', 'pauper', 'legacy']:
    accepted = next(a for a in acceptances['data_admissions']['formats'][fmt]['weekly_acceptances'] if a['week'] == '2026-W48')
    review = build_mtgo_weekly_review(ROOT, fmt, '2026-W48')
    assert set(review['event_ids']) == set(accepted['event_ids'])
    assert review['classifier']['subject_digest'] == accepted['accepted_classifier_subject'], fmt
    assert review['classification_review_digest'] == accepted['classification_review_digest'], fmt
    save(f'{fmt}-accepted-review.json', review)
    rows = []
    for source in review['records']:
        row = dict(source)
        rel, pointer = row['source_locator'].split('#')
        zone, index = pointer.split('/')
        path = ROOT / rel
        row['record_id'] = f'mtgo:{fmt}:{row["event_id"]}:{index}'
        row['source_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(enrich(row, json.loads(path.read_text())[zone][int(index)]))
    summary['formats'][fmt] = {'events': len(review['event_ids']), 'weekly_records': len(rows), 'accepted_classifier_matches': True, 'accepted_review_matches': True}
    if fmt == 'legacy':
        major = build_melee_review(ROOT, fmt, '484136')
        save('legacy-major-accepted-review.json', major)
        overlay = json.loads((ROOT / 'data/legacy/melee/classifications/484136.json').read_text())
        classifications = {r['participant_id']: r for r in overlay['records']}
        decks = {r['record_id']: r for r in _melee_decks(ROOT, fmt) if r['event_id'] == '484136'}
        for source in major['available_records']:
            row = dict(source)
            row['record_id'] = f'melee:legacy:484136:{row["participant_id"]}'
            captured = decks[row['record_id']]
            row['source_locator'] = captured['source_locator']
            row['classification'] = dict(classifications[row['participant_id']])
            row['classification']['status'] = row['classification_status']
            row['source_sha256'] = hashlib.sha256((ROOT / 'data/legacy/melee/events/484136.json').read_bytes()).hexdigest()
            rows.append(enrich(row, captured['deck']))
        summary['major'] = {'event_id': '484136', 'name': '2026 ASIA LEGACY CHAMPIONSHIP', 'available_records': len(major['available_records']), 'unavailable_records': major['unavailable_records'], 'retained_overlay_reproduced': True}
    with (OUT / f'{fmt}-captured.jsonl').open('w') as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(fmt, summary['formats'][fmt], 'captured', len(rows), flush=True)
save('capture-summary.json', summary)
