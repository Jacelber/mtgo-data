import json
from collections import Counter
from pathlib import Path
import argparse

parser = argparse.ArgumentParser(
    description="Compare captured baseline and runtime classifications on the same inputs."
)
parser.add_argument("--source-root", type=Path, help="Accepted for compatibility. Only captures are read.")
parser.add_argument("--output-dir", type=Path, required=True)
args = parser.parse_args()
out = args.output_dir.resolve()
seen = set()
report = {}
for fmt in ("modern", "standard", "pioneer", "pauper", "legacy"):
    old = {
        r["record_id"]: r
        for r in map(json.loads, (out / "baseline" / f"{fmt}-captured.jsonl").open())
    }
    groups = Counter()
    unknown = []
    input_changes = []
    checks = Counter()
    deltas = []
    for row in map(json.loads, (out / "runtime" / f"{fmt}-captured.jsonl").open()):
        rid = row["record_id"]
        seen.add(rid)
        a = old.pop(rid)
        i = row["identity"]
        b = a["identity"]
        if a["input_key"] != row["input_key"]:
            input_changes.append(rid)
        if a["classification_status"] != row["classification_status"]:
            unknown.append(rid)
        x = (b["parent_id"], b["subtype_id"])
        y = (i["parent_id"], i["subtype_id"])
        if x != y:
            groups[str(x) + " -> " + str(y)] += 1
            deltas.append(
                {
                    "record_id": rid,
                    "old": b,
                    "new": i,
                    "reasons": row.get("identity_diagnostics", {}).get("reasons"),
                }
            )
        checks.update(row.get("identity_diagnostics", {}).get("review_checks", []))
    report[fmt] = {
        "identity_changes": sum(groups.values()),
        "groups": dict(groups),
        "status_changes": unknown,
        "input_changes": input_changes,
        "missing": list(old),
        "review_checks": dict(checks),
    }
    (out / f"{fmt}-identity-deltas.json").write_text(
        json.dumps(deltas, ensure_ascii=False, indent=2)
    )
result = {"records": len(seen), "formats": report}
(out / "full-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
print("records", len(seen))
for fmt, r in report.items():
    print(
        fmt,
        r["identity_changes"],
        "groups",
        len(r["groups"]),
        "statuschanges",
        len(r["status_changes"]),
        "checks",
        r["review_checks"],
    )

raise SystemExit(
    any(r["status_changes"] or r["input_changes"] or r["missing"] for r in report.values())
)
