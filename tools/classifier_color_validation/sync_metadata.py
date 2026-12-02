"""Register approved policy outputs without altering recognition rules or input."""

import argparse
from pathlib import Path
import sys
import yaml

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source-root", type=Path, required=True)
args = parser.parse_args()
root = args.source_root.resolve()
sys.path.insert(0, str(root / "src"))
from mtgmeta.config import load_rule_set

names_path = root / "configs/mtgo_archetype_names.yaml"
mana_path = root / "configs/archetype_mana_identities.yaml"
names, mana = (
    yaml.safe_load(names_path.read_text()),
    yaml.safe_load(mana_path.read_text()),
)
index = {(r["format"], r["parent_id"], r.get("subtype_id")): r for r in names["names"]}
changed = []
for fmt in ["modern", "standard", "pioneer", "pauper", "legacy"]:
    rules = load_rule_set(root / "my_archetypes" / (fmt + ".yaml"))
    for (pid, sid), identity in rules.color_context.identities.items():
        assert all(
            isinstance(identity.get(k), str) and identity[k]
            for k in ["english", "chinese", "indicator"]
        ), (fmt, pid, sid, identity)
        key = fmt, pid, sid
        old = index.get(key)
        if old is None:
            old = dict(
                format=fmt,
                parent_id=pid,
                subtype_id=sid,
                review_status="approved",
                identity_key=f"{fmt}|{pid}|{sid or 'none'}",
            )
            names["names"].append(old)
            index[key] = old
        if (old.get("english"), old.get("chinese")) != (
            identity["english"],
            identity["chinese"],
        ):
            changed.append(key)
        old.update(english=identity["english"], chinese=identity["chinese"])
        mana["formats"][fmt]["approved"][pid + ("/" + sid if sid else "")] = [
            c.lower() for c in identity["indicator"]
        ]
names_path.write_text(
    yaml.safe_dump(names, allow_unicode=True, sort_keys=False, width=1000)
)
mana_path.write_text(
    yaml.safe_dump(mana, allow_unicode=True, sort_keys=False, width=1000)
)
print("registered outputs; changed names", len(changed))
