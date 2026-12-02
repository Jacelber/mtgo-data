import json, sys
from collections import Counter, defaultdict
from pathlib import Path
import argparse

parser = argparse.ArgumentParser(
    description="Compare same-input runtime classifications and independently confirmed historical cases."
)
parser.add_argument("--source-root", type=Path, required=True)
parser.add_argument("--output-dir", type=Path, required=True)
args = parser.parse_args()
root, out = args.source_root.resolve(), args.output_dir.resolve()
sys.path.insert(0, str(root / "src"))
from mtgmeta.config import load_rule_set

f = json.loads(
    (root / "tests/fixtures/classifier_color_confirmed_expectations.json").read_text()
)
expected = defaultdict(list)
for kind in ("identity_groups", "use_groups", "card_use_groups"):
    for group in f.get(kind, []):
        for rid in group["members"]:
            expected[rid].append((kind, group))
seen = set()
failures = []
report = {}
checked = 0
for fmt in ("modern", "standard", "pioneer", "pauper", "legacy"):
    rules = load_rule_set(root / "my_archetypes" / f"{fmt}.yaml")
    inds = rules.color_context.identities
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
        observation = row.get("identity_diagnostics", {}).get("observation", {})
        checks.update(row.get("identity_diagnostics", {}).get("review_checks", []))
        candidate = dict(
            parent_id=i["parent_id"],
            subtype_id=i["subtype_id"],
            chinese=i["subtype_chinese"] or i["parent_chinese"],
            english=i["subtype_english"] or i["parent_english"],
            parent_english=i["parent_english"],
            parent_chinese=i["parent_chinese"],
            indicator=inds.get(y, {}).get("indicator"),
        )
        for kind, g in expected.get(rid, []):
            checked += 1
            if kind == "identity_groups":
                diff = {
                    k: [g[k], candidate.get(k)]
                    for k in (
                        "parent_id",
                        "subtype_id",
                        "chinese",
                        "english",
                        "indicator",
                        "parent_chinese",
                        "parent_english",
                    )
                    if k in g and g[k] != candidate.get(k)
                }
            elif kind == "use_groups":
                diff = (
                    {}
                    if observation.get(g["field"]) == g["expected"]
                    else {g["field"]: [g["expected"], observation.get(g["field"])]}
                )
            else:
                uses = [
                    u
                    for u in observation.get("contributions", [])
                    if u["card"] == g["card"] and u["zone"] == g["zone"]
                ]
                extra = {c for u in uses for c in u["colors"]} - set(
                    g["allowed_colors"]
                )
                diff = (
                    {"missing_card_use": [g["card"], g["zone"]]}
                    if not uses
                    else {"unexpected_colors": sorted(extra)}
                    if extra
                    else {}
                )
            if diff:
                failures.append(
                    {
                        "record_id": rid,
                        "kind": kind,
                        "source": g["source"],
                        "diff": diff,
                    }
                )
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
missing = set(expected) - seen
result = {
    "records": len(seen),
    "checked": checked,
    "missing_reviewed": list(missing),
    "failures": failures,
    "formats": report,
}
(out / "full-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(
    "records",
    len(seen),
    "checked",
    checked,
    "missing",
    len(missing),
    "failures",
    len(failures),
)
print("failure groups", Counter((x["source"], str(x["diff"])) for x in failures))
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
    bool(
        failures
        or missing
        or any(
            r["status_changes"] or r["input_changes"] or r["missing"]
            for r in report.values()
        )
    )
)
