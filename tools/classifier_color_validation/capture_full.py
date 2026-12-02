"""Capture full retained input classifications, with identical-deck caching."""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source-root", type=Path, required=True)
parser.add_argument("--output-dir", type=Path, required=True)
parser.add_argument("--format", required=True)
args = parser.parse_args()
root, out = args.source_root.resolve(), args.output_dir.resolve()
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(root / "src"))
from mtgmeta.classifier_impact import _mtgo_decks, _melee_decks
from mtgmeta.classifier import classify_deck
from mtgmeta.classifier_cards import use_card_facts
from mtgmeta.config import load_rule_set
from mtgmeta.deck import deck_to_counts
from mtgmeta.weekly_review import _name_authority, _localized_identity, _classification

rules = load_rule_set(root / "my_archetypes" / (args.format + ".yaml"))
names = _name_authority(root, args.format)
cache, tally = {}, Counter()
started = time.time()
rows = _mtgo_decks(root, args.format) + _melee_decks(root, args.format)
path = out / (args.format + "-captured.jsonl")
with path.with_suffix(".tmp").open("w") as output, use_card_facts(rules.facts):
    for index, row in enumerate(rows):
        row["format"] = args.format
        row["counts"] = deck_to_counts(row["deck"])
        key = json.dumps(row["counts"], ensure_ascii=False, sort_keys=True)
        row["input_key"] = hashlib.sha256(key.encode()).hexdigest()
        if key not in cache:
            result = classify_deck(rules, row["deck"])
            cache[key] = dict(
                identity=_localized_identity(result, names),
                classification=_classification(result),
                classification_status=result.status,
            )
            diagnostic = getattr(result, "identity_diagnostics", None)
            if diagnostic is not None:
                cache[key]["identity_diagnostics"] = diagnostic
        row.update(cache[key])
        tally[row["classification_status"]] += 1
        output.write(json.dumps(row, ensure_ascii=False) + "\n")
        if index % 2000 == 0:
            print(
                args.format,
                index,
                dict(tally),
                "seconds",
                round(time.time() - started),
                flush=True,
            )
path.with_suffix(".tmp").replace(path)
summary = {
    "records": len(rows),
    "unique_decks": len(cache),
    "statuses": dict(tally),
    "seconds": round(time.time() - started, 1),
}
(out / (args.format + "-summary.json")).write_text(json.dumps(summary, indent=2))
print(args.format, summary, flush=True)
