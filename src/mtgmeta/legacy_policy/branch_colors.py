"""Role-based color additions for the final manual reconciliation.

No player, date, source cell or deck hash participates. Large reanimation
targets and free graveyard tools do not establish a casting color. Existing
explicit color paths remain authoritative in private_candidate.
"""

from dataclasses import replace

BASE = {
    "gwx-depths": set("WG"),
    "rakdos-reanimator": set("BR"),
    "mono-black-reanimator": set("B"),
    "bant-beanstalk": set("WUG"),
    "blue-artifacts": set("UR"),
    "boros-energy": set("WR"),
    "boros-initiative": set("WR"),
    "mono-black-midrange": set("B"),
    "azorius-control": set("WU"),
    "azorius-stoneblade": set("WU"),
    "death-and-taxes-yorion-mono-white": set("W"),
    "death-and-taxes-yorion-black-white": set("WB"),
    "dimir-tempo": set("UB"),
    "azorius-tempo": set("WU"),
}
LABEL = {"W": "白", "U": "蓝", "B": "黑", "R": "红", "G": "绿"}
GUILD = {
    "URG": "temur",
    "BG": "golgari",
    "BR": "rakdos",
    "WR": "boros",
    "WG": "selesnya",
    "UG": "simic",
    "WB": "orzhov",
    "WU": "azorius",
    "UB": "dimir",
    "UR": "izzet",
    "WUR": "jeskai",
    "UBR": "grixis",
    "BRG": "jund",
    "WUG": "bant",
    "WBR": "mardu",
    "WRG": "naya",
    "WUB": "esper",
    "WBG": "abzan",
    "UBG": "sultai",
}


def infer(parent, main, side):
    if parent not in BASE:
        return None
    from .color_uses import shared_audit
    observed = shared_audit(parent, main, side)
    if observed['issues']:
        return None
    extra = set(observed['colors']) - BASE[parent]
    if not extra:
        return ({"subtype": "selesnya", "subtypeName": "纯绿白", "evidence": []}
                if parent == "gwx-depths" else None)
    order = "WUBRG"
    allcolors = "".join(c for c in order if c in BASE[parent] | extra)
    return {
        "subtype": GUILD.get(allcolors, "multicolor"),
        "subtypeName": (
            "多色"
            if len(allcolors) >= 4
            else "混" + "".join(LABEL[c] for c in order if c in extra)
        ),
        "evidence": sorted({e['card'] for e in observed['evidence'] if e['color'] in extra}),
    }


def apply(result, main, side):
    if result.subtype_id is not None:
        return result
    color = infer(result.archetype_id, main, side)
    return (
        replace(result, subtype_id=color["subtype"], subtype_name=color["subtypeName"])
        if color
        else result
    )
