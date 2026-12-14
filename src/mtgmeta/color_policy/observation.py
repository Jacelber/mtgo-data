"""Family-scoped card uses evaluated by the shared payment engine."""

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, replace
from functools import lru_cache
from ..classifier_cards import deck_colors, ColorUse, _mana_support
from ..legacy_policy.color_uses import scoped_uses
from .families import reviewed_card_uses

LTR = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


def ck(cs):
    return "".join(c for c in "WUBRG" if c in {LTR.get(x, x) for x in cs}) or "C"


TRIBES = {
    "A048": "Human",
    "A050": "Ally",
    "A054": "Elemental",
    "A076": "Elemental",
    "A120": "Eldrazi",
    "A138": "Human",
}
CHANNEL = {
    "Boseiju, Who Endures": "G",
    "Otawara, Soaring City": "U",
    "Eiganjo, Seat of the Empire": "W",
    "Sokenzan, Crucible of Defiance": "R",
    "Takenuma, Abandoned Mire": "B",
}
TOOL = {
    "Prismatic Ending",
    "High Noon",
    "Nihil Spellbomb",
    "Aether Spellbomb",
    "Pyrite Spellbomb",
}
GATE_PARENTS = {
    "snacker-gates",
    "jeskai-caw-gates",
    "naya-gates",
    "selesnya-gates",
    "turbo-fog",
    "synthesizer-gates",
    "four-color-pestilence-gates",
    "temur-hawkeye",
    "naya-hawkeye",
    "gruul-hawkeye",
    "life-combo",
    "inside-out",
    "esper-midrange",
}


@lru_cache(maxsize=4)
def payment_facts(facts):
    raw = {
        n: {"faces": [asdict(f) for f in facts.cards[k].faces]}
        for n, k in facts.names.items()
    }
    fixed = {}
    for name, card in raw.items():
        front = card["faces"][0]
        if "Land" in front["type_line"]:
            continue
        for line in front["oracle_text"].split("\n"):
            if re.match(r"^\{T\}: Add |^\{1\}, \{T\}: Add ", line) and not any(
                value in line
                for value in [
                    "Spend this",
                    "any color",
                    "any type",
                    "chosen color",
                    "only to",
                    "for each",
                    "of your choice",
                ]
            ):
                colors = set(re.findall(r"\{([WUBRG])\}", line.split(".", 1)[0]))
                if colors:
                    fixed.setdefault(name, set()).update(colors)
    return raw, fixed


class PaymentObserver:
    def __init__(self, rules, registry, exceptions):
        from ..classifier_cards import card_facts

        self.facts = rules.facts or card_facts()
        self.raw, self.fixed = payment_facts(self.facts)
        self.groups = registry["review_groups"]
        self.exceptions = exceptions
        parents = rules.recognition_archetypes or rules.archetypes
        self.archetypes = {
            a.id: dict(
                color_profile=a.color_profile or "default", card_uses=dict(a.card_uses)
            )
            for a in parents
        }
        self.configs = {
            rules.format: {
                "recognition_archetypes": [
                    dict(id=a.id, rules=[dict(id=r.id) for r in a.rules])
                    for a in parents
                ]
            }
        }
        self.affinity_support = {
            self.facts.names.get(n, n): cs
            for n, cs in {
                "Wear/Tear": "WR",
                "Galvanic Blast": "R",
                "Kappa Cannoneer": "U",
                "Dispatch": "W",
                "Ghirapur Aether Grid": "R",
                "Whipflare": "R",
                "Portable Hole": "W",
                "Kaito, Bane of Nightmares": "UB",
                "Sheltered by Ghosts": "W",
                "Lavinia, Azorius Renegade": "WU",
                "Teferi, Time Raveler": "WU",
                "Pinnacle Emissary": "UR",
            }.items()
        }

    def observe(self, row):
        F, FM, fixed = self.facts, self.raw, self.fixed
        ARCH = {row["format"]: self.archetypes}
        GROUP, USE_EXCEPTIONS = self.groups, self.exceptions
        AFFINITY_CASTING_SUPPORT, configs = self.affinity_support, self.configs

        def fact(name):
            return F.cards.get(F.names.get(name, name))

        def sources(counts):
            return _mana_support(
                [(fact(n), q) for n, q in counts.items() if q and fact(n)]
            )

        fmt = row["format"]
        parent = row["identity"]["parent_id"]
        m, s = row["counts"]
        a = ARCH[fmt].get(parent, {})
        # Keep current family casting profiles; sandbox payment semantics remain shared.
        profile = a.get("color_profile", "default")
        uses = {
            **(a.get("card_uses") or {}),
            "Street Wraith": "noncast",
            "Haywire Mite": "noncast",
        }
        uses.update(reviewed_card_uses(row))
        # Exact-list exceptions were expressly approved as exceptions, not rules for
        # every deck carrying that card. Match normalized contents, never source IDs.
        normalized = [
            sorted((fact(n).key if fact(n) else n, q) for n, q in z.items())
            for z in (m, s)
        ]
        fingerprint = hashlib.sha256(
            json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()
        exception = USE_EXCEPTIONS.get(fmt + "/" + fingerprint, {})
        uses.update(exception.get("uses", {}))
        if fmt == "modern" and parent == "leyline-fling":
            uses["Poison Dart Frog"] = "noncast"
        if fmt == "legacy" and parent == "necro-storm":
            uses.update(
                {"Gaea's Will": "noncast", "Chancellor of the Annex": "noncast"}
            )
        ov = {}
        if fmt == "legacy":
            rule = row["classification"]["selected"]["rule_id"]
            role = next(
                (
                    ar["id"]
                    for ar in configs[fmt].get("recognition_archetypes", [])
                    if any(x["id"] == rule for x in ar.get("rules", []))
                ),
                parent,
            )
            ov, _ = scoped_uses(role, dict(m), dict(s))
            # Melee retains both face names; overrides require canonical card keys.
            ov = {(z, fact(n).key if fact(n) else n): v for (z, n), v in ov.items()}
        initial = sources(dict(Counter(m) + Counter(s)))
        support = set(initial)
        eligible = {}
        for _ in range(8):
            previous = set(support)
            for n, cs in fixed.items():
                if not m.get(n):
                    continue
                cost = FM[n]["faces"][0]["mana_cost"]
                need = set(re.findall(r"\{([WUBRG])\}", cost))
                hybrid = re.findall(r"\{([WUBRG])/([WUBRG])\}", cost)
                if need <= support and all({x, y} & support for x, y in hybrid):
                    eligible[n] = ck(cs)
                    support |= cs
            if previous == support:
                break
        gid = GROUP.get(fmt + "/" + parent)
        tribe = TRIBES.get(gid)
        if fmt == "modern" and parent in {"eldrazi-aggro", "five-color-humans"}:
            tribe = "Eldrazi" if parent == "eldrazi-aggro" else "Human"
        tribal_sources = [
            n
            for n in ["Cavern of Souls", "Secluded Courtyard", "Unclaimed Territory"]
            if m.get(n)
        ]
        gate_sources = [
            n
            for n in [
                "Citadel Gate",
                "Cliffgate",
                "Manor Gate",
                "Sea Gate",
                "Black Dragon Gate",
            ]
            if m.get(n)
        ]
        artifact_gate = (
            parent == "boros-synthesizer"
            and m.get("Cryogen Relic")
            and m.get("Cast Down")
            and not m.get("Experimental Synthesizer")
        )
        gate = (
            fmt == "pauper"
            and (parent in GATE_PARENTS or artifact_gate)
            and sum(m[n] for n in gate_sources) >= 2
        )
        ordinary = deck_colors(m, s, profile=profile, facts=F, uses=uses, overrides=ov)
        for z, cs in [("main", m), ("side", s)]:
            for n in cs:
                f = fact(n)
                if not f:
                    continue
                old = ov.get((z, f.key), ColorUse("reviewed-payment"))
                extra = support - initial
                abilities = set(old.abilities)
                if (
                    tribe
                    and tribal_sources
                    and "Creature" in f.faces[0].type_line
                    and re.search(r"\b" + tribe + r"\b", f.faces[0].type_line)
                ):
                    extra |= set("WUBRG")
                    # Ramp Elementals can pay either half of Emptiness with
                    # tribal lands. Leave the ordinary land observation intact.
                    if (
                        fmt == "standard"
                        and parent == "temur-elementals"
                        and f.key == "Emptiness"
                        and ck(ordinary.colors) == "URG"
                    ):
                        old = replace(
                            old,
                            paid_colors=frozenset("WB"),
                            reason="ramp-elementals:tribal-hybrid",
                        )
                    if n == "Wastescape Battlemage":
                        abilities |= set("UG")
                    if n == "Nulldrifter":
                        abilities.add("U")
                if gate and n not in {
                    "Sneaky Snacker",
                    "Faerie Macabre",
                    "Street Wraith",
                }:
                    extra |= set("WUBRG")
                if (
                    fmt == "modern"
                    and parent == "affinity"
                    and any(
                        m.get(source)
                        for source in (
                            "Mox Opal",
                            "Springleaf Drum",
                            "Glimmervoid",
                            "Spire of Industry",
                            "City of Brass",
                            "Mana Confluence",
                        )
                    )
                ):
                    # W/X confirmed this family's normal casting routes. This is a finite
                    # reviewed card-use set, not shared rainbow-source support for any spell.
                    extra |= set(AFFINITY_CASTING_SUPPORT.get(f.key, ""))
                if fmt == "pauper" and parent == "ephemerate":
                    # AU–AW explicitly approved these casting/flashback uses with these
                    # artifacts. This is not a shared rainbow-source policy.
                    waterskin = bool(m.get("Bender's Waterskin"))
                    ornament = bool(m.get("Bonder's Ornament"))
                    if (
                        (waterskin or ornament)
                        and n in {"Crypt Incursion", "Extract a Confession"}
                    ) or (
                        waterskin
                        and n
                        in {
                            "Plague Spores",
                            "Moment's Peace",
                            "Mystical Teachings",
                            "Ephemerate",
                            "Weather the Storm",
                            "Sprout Swarm",
                            "Ancient Grudge",
                        }
                    ):
                        extra |= set("WUBRG")
                if (
                    fmt == "legacy"
                    and parent == "necro-storm"
                    and n in {"Veil of Summer", "Natural State", "Nature's Claim"}
                    and m.get("Elvish Spirit Guide")
                ):
                    extra.add("G")
                if (
                    fmt == "standard"
                    and parent == "changelings"
                    and n == "Voja, Jaws of the Conclave"
                    and tribal_sources
                ):
                    extra |= set("WRG")
                ov[z, f.key] = replace(
                    old,
                    support=old.support | frozenset(extra),
                    abilities=frozenset(abilities),
                )
        obs = deck_colors(m, s, profile=profile, facts=F, uses=uses, overrides=ov)
        color = set(ck(obs.colors)) - {"C"}
        internal = set(color)
        extrauses = []
        if fmt == "legacy" and parent == "necro-storm":
            # AX–AY is an explicitly confirmed family exception, not generic rainbow support.
            if m.get("Borne Upon a Wind") and any(
                m.get(n) for n in ["Lotus Petal", "Manamorphose", "Gemstone Mine"]
            ):
                color.add("U")
                internal.add("U")
                extrauses.append(
                    {
                        "zone": "main",
                        "card": "Borne Upon a Wind",
                        "quantity": m["Borne Upon a Wind"],
                        "colors": "U",
                        "reason": "AX已确认死冥风暴专用支付例外",
                    }
                )
            if (
                m.get("Boseiju, Who Endures") or s.get("Boseiju, Who Endures")
            ) and m.get("Elvish Spirit Guide"):
                color.add("G")
                internal.add("G")
                extrauses.append(
                    {
                        "zone": "side" if s.get("Boseiju, Who Endures") else "main",
                        "card": "Boseiju, Who Endures",
                        "quantity": m.get("Boseiju, Who Endures", 0)
                        + s.get("Boseiju, Who Endures", 0),
                        "colors": "G",
                        "reason": "AY已确认独立Spirit Guide／Petal支付魂力的家族例外",
                    }
                )
        costs = [
            ("Nulldrifter", "U", "呼魂2U"),
            ("High Noon", "R", "启动4R"),
            ("Nihil Spellbomb", "B", "牺牲后支付B抓牌"),
            ("Aether Spellbomb", "U", "支付U回手"),
            ("Pyrite Spellbomb", "R", "支付R伤害"),
            ("Path of Peril", "WB", "cleave 4WB"),
            ("Pact of Negation", "U", "下回合维持支付3UU"),
        ]
        if fmt == "modern" and parent == "mono-blue-belcher":
            costs.append(
                ("Tameshi, Reality Architect", "W", "已确认家族内启动XW取回Lotus Bloom")
            )
        if fmt == "modern" and parent == "broodscale-combo":
            costs.append(("Wastescape Battlemage", "U", "蓝色增幅1U"))
        if fmt == "modern" and parent == "hardened-scales":
            costs.append(("Zabaz, the Glimmerwasp", "R", "红色启动"))
        for z, cs in [("main", m), ("side", s)]:
            for n, co, why in costs:
                if cs.get(n) and set(co) <= support and set(co) - internal:
                    added = set(co) - internal
                    extrauses.append(
                        {
                            "zone": z,
                            "card": n,
                            "quantity": cs[n],
                            "colors": ck(added),
                            "reason": why,
                        }
                    )
                    internal |= added
                    if n not in TOOL:
                        color |= added
            for n, c in CHANNEL.items():
                if not cs.get(n):
                    continue
                other = dict(m)
                if z == "main":
                    other[n] -= 1
                if (
                    c in sources(other) | set("".join(eligible.values()))
                    and c not in internal
                ):
                    extrauses.append(
                        {
                            "zone": z,
                            "card": n,
                            "quantity": cs[n],
                            "colors": c,
                            "reason": "由另一来源支付魂力",
                        }
                    )
                    color.add(c)
                    internal.add(c)
                elif c not in sources(other) | set("".join(eligible.values())) and not (
                    fmt == "legacy"
                    and parent == "necro-storm"
                    and n == "Boseiju, Who Endures"
                    and m.get("Elvish Spirit Guide")
                ):
                    independent = {
                        LTR[x]
                        for v in obs.contributions
                        if v.card not in CHANNEL
                        for x in v.colors
                    }
                    independent |= set(
                        "".join(
                            v["colors"] for v in extrauses if v["card"] not in CHANNEL
                        )
                    )
                    if c not in independent:
                        color.discard(c)
                        internal.discard(c)
            if cs.get("Prismatic Ending") and support - internal:
                extrauses.append(
                    {
                        "zone": z,
                        "card": "Prismatic Ending",
                        "quantity": cs["Prismatic Ending"],
                        "colors": ck(support - internal),
                        "reason": "收敛额外用途；仅作具体家族内部记录候选",
                    }
                )
                internal |= support
        # Snacker cast colour is retained internally, but does not by itself split reviewed Terror families.
        if fmt == "pauper" and parent in {"mono-blue-terror", "izzet-terror"}:
            without = deck_colors(
                {n: q for n, q in m.items() if n != "Sneaky Snacker"},
                {n: q for n, q in s.items() if n != "Sneaky Snacker"},
                profile=profile,
                facts=F,
                uses=uses,
                overrides={k: v for k, v in ov.items() if k[1] != "Sneaky Snacker"},
            )
            color = set(ck(without.colors)) - {"C"}
        if fmt == "modern" and parent == "amulet-titan":
            for n, co in [
                ("Slayers' Stronghold", "WR"),
                ("Sunhome, Fortress of the Legion", "WR"),
                ("Hanweir Battlements", "R"),
            ]:
                if m.get(n) and (
                    set(co) <= support
                    or (
                        n == "Hanweir Battlements"
                        and m.get("Crumbling Vestige")
                        and m.get("Amulet of Vigor")
                    )
                ):
                    extrauses.append(
                        {
                            "zone": "main",
                            "card": n,
                            "quantity": m[n],
                            "colors": co,
                            "reason": "已确认护身符家族地牌启动用途；Vestige仅适用于此家族已确认路线",
                        }
                    )
                    color |= set(co)
                    internal |= set(co)
        if exception.get("classification_uses"):
            mapped = deck_colors(
                m,
                s,
                profile=profile,
                facts=F,
                uses={**uses, **exception["classification_uses"]},
                overrides=ov,
            )
            color = set(ck(mapped.colors)) - {"C"}
        return {
            "ordinary_colors": ck(ordinary.colors),
            "colors": ck(color),
            "internal_colors": ck(internal),
            "source_colors": ck(support),
            "nonland_sources": eligible,
            "gate_sources": gate_sources if gate else [],
            "tribal_sources": tribal_sources if tribe else [],
            "contributions": list(map(asdict, obs.contributions)),
            "extra_uses": extrauses,
            "payment_issues": list(obs.payment_issues),
            "missing": list(obs.missing),
            "unresolved": list(obs.unresolved_uses),
            "group": gid,
        }
