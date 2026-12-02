"""Check the merged shared payment engine against captured accepted inputs."""
import json
import sys
from pathlib import Path
from collections import Counter

import argparse
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--output-dir', type=Path, required=True)
args = parser.parse_args()
ROOT = args.source_root.resolve()
OUT = args.output_dir.resolve()
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'src'))
from mtgmeta.classifier import classify_deck
from mtgmeta.config import load_rule_set
from mtgmeta.weekly_review import _localized_identity, _name_authority, _classification

for fmt in ['modern', 'standard', 'pioneer', 'pauper', 'legacy']:
    rules = load_rule_set(ROOT / 'my_archetypes' / f'{fmt}.yaml')
    names = _name_authority(ROOT, fmt)
    counts = Counter()
    with (OUT / f'{fmt}-engine-results.jsonl').open('w') as output:
        for line in (OUT / f'{fmt}-captured.jsonl').read_text().splitlines():
            row = json.loads(line)
            try:
                result = classify_deck(rules, row['deck'])
                row['engine_classification'] = _classification(result)
                row['engine_identity'] = _localized_identity(result, names)
                old = (row['classification_status'], row['identity']['parent_id'], row['identity']['subtype_id'])
                new = (result.status, result.archetype_id, result.subtype_id)
                row['engine_changed'] = old != new
                counts['changed' if old != new else 'unchanged'] += 1
            except Exception as error:
                row['engine_error'] = repr(error)
                counts['errors'] += 1
            output.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(fmt, dict(counts), flush=True)
