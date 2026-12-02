"""Role-based color evidence for the accepted Legacy identity policy."""

import re
from .card_data import shared_fact

ORDER = "WUBRG"
letterzh = dict(zip(ORDER, "白蓝黑红绿"))
guild = {
    "W": "纯白",
    "U": "纯蓝",
    "B": "纯黑",
    "R": "纯红",
    "G": "纯绿",
    "WU": "蓝白",
    "WB": "白黑",
    "WR": "红白",
    "WG": "白绿",
    "UB": "蓝黑",
    "UR": "红蓝",
    "UG": "蓝绿",
    "BR": "红黑",
    "BG": "黑绿",
    "RG": "红绿",
    "WUB": "艾斯波",
    "WUR": "洁斯凯",
    "WUG": "班特",
    "WBR": "玛尔都",
    "WBG": "阿布赞",
    "WRG": "纳雅",
    "UBR": "格利极",
    "UBG": "苏勒台",
    "URG": "铁木尔",
    "BRG": "勇德",
}


def ordered(cs):
    return "".join(c for c in ORDER if c in cs)


def colorname(cs):
    s = ordered(cs)
    if not s:
        return "无色"
    full = "".join(letterzh[c] for c in s)
    return (
        guild[s] + ("（" + full + "）" if len(s) == 3 else "")
        if s in guild
        else ("五色" if len(s) == 5 else "四色") + "（" + full + "）"
    )


def card_fact(n):
    return shared_fact(n)


def front(n):
    f = card_fact(n)
    return (
        {**f, **f.get("card_faces", [{}])[0]}
        if f.get("card_faces") and n != "Wear/Tear"
        else f
    )


def requirements(cost):
    fixed = set()
    hybrid = []
    for token in re.findall(r"\{([^}]+)\}", cost or ""):
        if token in ORDER:
            fixed.add(token)
        elif "/" in token:
            if "P" in token or "2" in token:
                continue
            cs = set(token.split("/")) & set(ORDER)
            if cs:
                hybrid.append(cs)
    return fixed, hybrid


def spellreq(n):
    f = front(n)
    if "Land" in f.get("type_line", "") and not f.get("mana_cost"):
        return set(), []
    if "mana_cost" in f:
        return requirements(f["mana_cost"])
    return set(), []


FREE = {
    "Haywire Mite": "Owner明确例外：Mite单独不计绿",
    "Faerie Macabre": "使用弃牌异能，不计黑",
    "Surgical Extraction": "已确认按免费工具使用，不计黑",
    "Nihil Spellbomb": "可选抽牌不单独计黑",
    "Mutagenic Growth": "已确认支付生命用途",
    "Gut Shot": "已确认支付生命用途",
    "Dismember": "已确认支付生命用途",
    "Phyrexian Metamorph": "已确认工具用途可支付生命",
    "Elvish Spirit Guide": "放逐产费，不因自身费用计绿",
    "Simian Spirit Guide": "放逐产费，不因自身费用计红",
}
TARGETS = {
    "Atraxa, Grand Unifier",
    "Archon of Cruelty",
    "Griselbrand",
    "Ashen Rider",
    "Serra's Emissary",
    "Raph & Mikey, Troublemakers",
    "Koma, World-Eater",
    "Borborygmos Enraged",
    "Sire of Insanity",
    "Ghalta, Stampede Tyrant",
    "Valgavoth, Terror Eater",
    "Abdel Adrian, Gorion's Ward",
    "Colossal Grave-Reaver",
}
TARGETS.add("Worldgorger Dragon")  # Reanimation-loop target, not a red casting plan.
ABILITIES = {
    "Ancestral Vision": ("U", "无普通法术力费用，使用蓝色延缓费用"),
    "Boseiju, Who Endures": ("G", "已确认魂力用途"),
    "Mishra's Research Desk": ("R", "已确认返场资源用途"),
    "Aether Spellbomb": ("U", "回手工具的启动费用"),
    "Pyrite Spellbomb": ("R", "伤害工具的启动费用"),
    "Otawara, Soaring City": ("U", "魂力回手用途"),
}


def audit(r):
    """All ordinary payment semantics come from the shared engine."""
    from .color_uses import shared_audit
    return shared_audit(r["candidate"]["parent"], r["main"], r["side"])
