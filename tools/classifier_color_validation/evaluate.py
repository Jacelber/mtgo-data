"""Compare approved sandbox decisions with the latest accepted baseline."""
import json
import sys
from pathlib import Path
from collections import Counter
import yaml

import argparse
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--output-dir', type=Path, required=True)
args = parser.parse_args()
ROOT = args.source_root.resolve()
SANDBOX = ROOT
OUT = args.output_dir.resolve()
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(SANDBOX / 'src'))
sys.path.insert(0, str(SANDBOX / 'tools'))
import classifier_color_sandbox_observer as observer
from classifier_color_sandbox_policy import propose, original_identity

observer.configure(ROOT)
registry = json.loads((SANDBOX / 'src/mtgmeta/color_policy/families.json').read_text())
current = yaml.safe_load((ROOT / 'configs/archetype_mana_identities.yaml').read_text())
for fmt, entry in current['formats'].items():
    registry['indicators'][fmt].update({key: ''.join(c for c in 'WUBRG' if c.lower() in colors) or 'C' for key, colors in entry['approved'].items()})

summary = {}
for fmt in ['modern', 'standard', 'pioneer', 'pauper', 'legacy']:
    counts = Counter()
    with (OUT / f'{fmt}-results.jsonl').open('w') as output:
        for line in (OUT / f'{fmt}-captured.jsonl').read_text().splitlines():
            row = json.loads(line)
            counts['records'] += 1
            if row['classification_status'] == 'classified':
                try:
                    row['observed'] = observer.observe(row)
                    row['baseline'] = original_identity(row, registry['indicators'])
                    row.update(propose(row, registry))
                    a, b = row['baseline'], row['candidate']
                    row['changed_fields'] = [key for key in a if a[key] != b[key]]
                    counts['changed' if row['changed_fields'] else 'unchanged'] += 1
                    if row['review_checks']:
                        counts['boundary'] += 1
                except Exception as error:
                    row['validation_error'] = repr(error)
                    counts['validation_errors'] += 1
            else:
                counts[row['classification_status']] += 1
            output.write(json.dumps(row, ensure_ascii=False) + '\n')
    summary[fmt] = dict(counts)
    print(fmt, dict(counts), flush=True)
(OUT / 'evaluation-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
