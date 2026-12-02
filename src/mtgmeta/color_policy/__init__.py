"""Approved family identities over shared payment evidence for every format.

Recognition remains source independent. Unregistered color combinations retain
their recognized identity and carry review evidence; they never invent a name.
"""

from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

import yaml

from ..rules import ArchetypeDefinition, SubtypeDefinition
from .families import propose, apply_registered_names
from .observation import PaymentObserver

ROOT = Path(__file__).parent


@lru_cache(maxsize=None)
def data(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))


def letters(colors):
    return "".join(c for c in "WUBRG" if c.lower() in colors or c in colors) or "C"


@lru_cache(maxsize=1)
def code_subject():
    return {
        p.name: sha256(p.read_text(encoding="utf8").encode()).hexdigest()
        for p in sorted(ROOT.iterdir())
        if p.suffix in {".py", ".json"}
    }


def targets(registry, fmt):
    for key, value in registry.get("catalog", {}).items():
        if key.startswith(fmt + "/"):
            yield value
    for key, policy in registry["families"].items():
        if key.startswith(fmt + "/"):
            parent = key.split("/", 1)[1]
            for value in [policy.get("target"), *policy.get("branches", {}).values()]:
                if value:
                    yield {"parent_id": parent, **value}
    # These structural routes are explicitly scoped by the implementation.
    for key, value in registry.get("strategy_targets", {}).items():
        owner = (
            "legacy"
            if key.startswith("legacy-") or key == "boros-stoneblade"
            else "pauper"
            if key.startswith("screech/")
            else "modern"
        )
        if fmt == owner:
            yield value


def is_full_subtype_name(parent, subtype):
    return (parent, subtype) in _full_names()


@lru_cache(maxsize=1)
def _full_names():
    registry = data("families.json")
    return frozenset(
        (t.get("parent_english"), t.get("english"))
        for fmt in registry["indicators"]
        for t in targets(registry, fmt)
        if t.get("subtype_id")
    )


class ColorContext:
    def __init__(self, base, root=None):
        self.base = base
        self.registry = deepcopy(data("families.json"))
        metadata = data("baseline_metadata.json")
        if root is not None:
            metadata = {
                "names": yaml.safe_load(
                    (root / "configs/mtgo_archetype_names.yaml").read_text()
                )["names"],
                "indicators": {
                    f: v["approved"]
                    for f, v in yaml.safe_load(
                        (root / "configs/archetype_mana_identities.yaml").read_text()
                    )["formats"].items()
                },
            }
        self.names = {
            (r["parent_id"], r.get("subtype_id")): r
            for r in metadata["names"]
            if r["format"] == base.format
            and (
                r.get("review_status") == "approved"
                or r.get("review_status")
                == {"english": "approved", "chinese": "approved"}
            )
        }
        self.registry["indicators"][base.format].update(
            {
                key: letters(value)
                for key, value in metadata["indicators"].get(base.format, {}).items()
            }
        )
        self.observer = PaymentObserver(
            base, self.registry, data("use_exceptions.json")
        )
        self.identities = {}
        for parent in base.archetypes:
            self._original(parent.id, None, parent.name, parent.name)
            for child in parent.subtypes:
                self._original(parent.id, child.id, parent.name, child.name)
        for target in targets(self.registry, base.format):
            pid, sid = target["parent_id"], target.get("subtype_id")
            parent = self.identities.get((pid, None), {})
            entry = dict(parent, **target)
            entry.setdefault("subtype_id", None)
            self.identities[pid, sid] = entry
            if sid is not None:
                self.identities.setdefault(
                    (pid, None),
                    dict(
                        entry,
                        subtype_id=None,
                        chinese=entry.get("parent_chinese"),
                        english=entry.get("parent_english"),
                    ),
                )
                self.identities[pid, None].update(
                    parent_chinese=entry["parent_chinese"],
                    parent_english=entry["parent_english"],
                    chinese=entry["parent_chinese"],
                    english=entry["parent_english"],
                )
        # Approved unsplit families expose no obsolete strategy/color children.
        for key, policy in self.registry["families"].items():
            if key.startswith(base.format + "/") and policy["mode"] == "unsplit":
                pid = key.split("/", 1)[1]
                for identity in list(self.identities):
                    if identity[0] == pid and identity[1] is not None:
                        del self.identities[identity]
        for entry in self.identities.values():
            apply_registered_names(entry, base.format, self.registry)
        self._subject = {
            "version": "reviewed-colors-v1",
            "implementation": code_subject(),
            "outputs": sorted(
                self.identities.values(),
                key=lambda r: (r["parent_id"], r.get("subtype_id") or ""),
            ),
        }

    def _original(self, pid, sid, parent_name, name):
        key = pid + ("/" + sid if sid else "")
        approved = self.names.get((pid, sid), {})
        parent = self.names.get((pid, None), {})
        indicator = self.registry["indicators"][self.base.format].get(
            key, self.registry["indicators"][self.base.format].get(pid)
        )
        self.identities[pid, sid] = dict(
            parent_id=pid,
            subtype_id=sid,
            chinese=approved.get("chinese", name),
            english=approved.get("english", name),
            parent_chinese=parent.get("chinese", parent_name),
            parent_english=parent.get("english", parent_name),
            indicator=indicator,
        )

    def subject(self):
        return self._subject

    def resolve(self, result, main, side):
        if result.status != "classified":
            return result
        from ..classifier_cards import normalize_counts

        pid, sid = result.archetype_id, result.subtype_id
        parent = self.names.get((pid, None), {})
        exact = self.names.get((pid, sid), {})
        row = {
            "format": self.base.format,
            "identity": dict(
                parent_id=pid,
                subtype_id=sid,
                parent_chinese=parent.get("chinese", result.archetype_name),
                parent_english=parent.get("english", result.archetype_name),
                subtype_chinese=exact.get("chinese") if sid else None,
                subtype_english=exact.get("english", result.subtype_name)
                if sid
                else None,
            ),
            "counts": [normalize_counts(main), normalize_counts(side)],
            "classification": {"selected": {"rule_id": result.selected_rule_id}},
        }
        row["observed"] = self.observer.observe(row)
        proposal = propose(row, self.registry)
        target = proposal["candidate"]
        key = (target["parent_id"], target["subtype_id"])
        if key not in self.identities:
            raise ValueError(f"unregistered unified output: {self.base.format}/{key}")
        diagnostic = {
            "observation": row["observed"],
            "reasons": proposal["reasons"],
            "review_checks": proposal["review_checks"],
            "policy": proposal["policy"],
        }

        def remap(match):
            if match.archetype_id != pid:
                return match
            return replace(
                match,
                archetype_id=target["parent_id"],
                archetype_name=target["parent_english"],
                subtype_id=target["subtype_id"],
                subtype_name=target["english"] if target["subtype_id"] else None,
            )

        return replace(
            result,
            archetype_id=target["parent_id"],
            archetype_name=target["parent_english"],
            subtype_id=target["subtype_id"],
            subtype_name=target["english"] if target["subtype_id"] else None,
            matched_rules=tuple(map(remap, result.matched_rules)),
            top_priority_matches=tuple(map(remap, result.top_priority_matches)),
            overridden_matches=tuple(map(remap, result.overridden_matches)),
            identity_diagnostics=diagnostic,
        )


def prepare(rules, root=None):
    base = replace(rules, color_policy=None, color_context=None)
    context = ColorContext(base, root)
    groups = {}
    for (pid, sid), entry in context.identities.items():
        groups.setdefault(pid, []).append(entry)
    outputs = tuple(
        ArchetypeDefinition(
            pid,
            context.identities[pid, None]["parent_english"],
            0,
            tuple(
                SubtypeDefinition(r["subtype_id"], r["english"], pid)
                for r in rows
                if r["subtype_id"]
            ),
            (),
            allow_parent_members=(rules.format + '/' + pid in context.registry.get('parent_members', [])),
        )
        for pid, rows in sorted(groups.items())
    )
    return replace(rules, archetypes=outputs, color_context=context,
                   recognition_archetypes=rules.recognition_archetypes or rules.archetypes)


def context_for(rules):
    return (
        rules.color_context
        if rules.color_context is not None
        else prepare(rules).color_context
    )
