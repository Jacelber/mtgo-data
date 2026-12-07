"""Approved family mapping; never infer a category/name from a colour set.

Recognition, payment observation, approved family definitions, and presentation
are separate inputs. This module has no event/player/record-specific decisions.
Unregistered branches produce review evidence, not fabricated classifications.
"""

from __future__ import annotations

from copy import deepcopy
import re

from .strategy import strategy_parent

IDENTITY_FIELDS = (
    "parent_id",
    "subtype_id",
    "chinese",
    "english",
    "indicator",
    "parent_chinese",
    "parent_english",
)


def reviewed_card_uses(row: dict) -> dict:
    """Scoped noncasting roles confirmed in the Q boundary review."""
    if (
        row["format"] == "legacy"
        and row["identity"]["parent_id"] == "mono-red-prison"
        and row["counts"][0].get("Moggcatcher")
    ):
        # Keep the land face as a mana source. Only the creature casting role
        # is excluded; other black spells still establish black normally.
        return {"Boggart Trawler": "noncast"}
    return {}


def original_identity(row: dict, indicators: dict) -> dict:
    old = row["identity"]
    key = old["parent_id"] + ("/" + old["subtype_id"] if old["subtype_id"] else "")
    indicator = indicators[row["format"]].get(
        key, indicators[row["format"]].get(old["parent_id"])
    )
    if indicator is None:
        raise ValueError(f"Missing registered indicator: {row['format']}/{key}")
    return dict(
        parent_id=old["parent_id"],
        subtype_id=old["subtype_id"],
        chinese=old.get("subtype_chinese") or old["parent_chinese"],
        english=old.get("subtype_english") or old["parent_english"],
        parent_chinese=old["parent_chinese"],
        parent_english=old["parent_english"],
        indicator=indicator,
    )


def apply_registered_names(out: dict, fmt: str, registry: dict) -> None:
    """Naming is independent of unresolved payment evidence."""
    key = fmt + "/" + out["parent_id"]
    names = registry.get("name_cleanup", {})
    parent_name = names.get(key)
    exact_name = names.get(key + ("/" + out["subtype_id"] if out["subtype_id"] else ""))
    if parent_name:
        out.update(
            parent_chinese=parent_name["chinese"], parent_english=parent_name["english"]
        )
    if exact_name:
        out.update(chinese=exact_name["chinese"], english=exact_name["english"])
    # Owner's explicit global spelling rule for color-count labels. Do not
    # rewrite unrelated established names such as Four Horsemen.
    for field in ("english", "parent_english"):
        out[field] = re.sub(r"\bFour-Color\b", "4-Color", out[field], flags=re.I)
        out[field] = re.sub(r"\bFive-Color\b", "5-Color", out[field], flags=re.I)


def esper_lesson_toolbox(row: dict) -> bool:
    """R02's scoped display exception; payment evidence remains unchanged.

    Only the reviewed sideboard red Lessons may be hidden by the Esper label.
    An independent red use, including a main-deck Lesson, exits this exception.
    """
    main, _side = row["counts"]
    red_uses = [
        use
        for use in row["observed"].get("contributions", [])
        if "red" in use["colors"]
    ]
    return bool(
        main.get("Persist")
        and main.get("Archon of Cruelty")
        and (main.get("Professor of Symbology") or main.get("Divide by Zero"))
        and red_uses
        and all(
            use["zone"] == "side"
            and use["card"] in {"Price of Freedom", "Iroh's Demonstration"}
            for use in red_uses
        )
    )


def propose(row: dict, registry: dict) -> dict:
    """Return a review candidate. New samples still require the weekly review."""
    out = original_identity(row, registry["indicators"])
    fmt, parent = row["format"], row["identity"]["parent_id"]
    obs, (main, _side) = row["observed"], row["counts"]
    reason, checks = [], []
    if (
        not (obs["missing"] or obs["unresolved"])
        and fmt == "legacy"
        and parent == "jeskai-control"
        and obs["colors"] == "WU"
    ):
        if (
            main.get("Phyrexian Dreadnought", 0) >= 2
            and main.get("Nulldrifter", 0) >= 3
            and main.get("Strict Proctor", 0) >= 3
            and main.get("Torpor Orb", 0) + main.get("Stifle", 0) >= 3
        ):
            return dict(
                candidate=deepcopy(
                    registry["strategy_targets"]["legacy-azorius-stiflenought"]
                ),
                reasons=["S09：压制进场副作用与大生物的完整计划优先于控制标签"],
                review_checks=[],
                policy="stiflenought-engine",
            )
    routed, route_reason = (
        strategy_parent(row)
        if not (obs["missing"] or obs["unresolved"])
        else (None, None)
    )
    if routed:
        target = registry.get("catalog", {}).get(fmt + "/" + routed)
        if target:
            out.update(target)
            parent = routed
            reason.append(route_reason)
        else:
            checks.append("策略去向尚未登记，保持原分类供审阅")
    policy = registry["families"].get(fmt + "/" + parent)
    uncovered_branch = (
        "已明确分支的家族出现未覆盖构筑；保持现有作为对照，待审去向，不自动新增颜色子类"
    )
    colors = obs["colors"]
    if obs["missing"] or obs["unresolved"]:
        checks.append("支付事实或用途未决，不能以缺失信息确认颜色兼容")
        apply_registered_names(out, fmt, registry)
        return dict(
            candidate=out, reasons=reason, review_checks=checks, policy="unresolved"
        )
    if policy:
        mode = policy["mode"]
        reason.append(policy["reason"])
        if mode == "unsplit":
            out.update(policy.get("target", {}))
        else:
            branch = colors
            if mode == "fire-crystal":
                has_crystal = main.get("The Fire Crystal", 0) + _side.get(
                    "The Fire Crystal", 0
                )
                branch = "WUR" if has_crystal else "WU"
                if set(colors) & {"B", "G"}:
                    checks.append(
                        "神器家族另有黑／绿用途，需核对是否超出已确认蓝白／洁斯凯边界"
                    )
            elif mode == "sam-engine":
                bombardment = main.get("Goblin Bombardment", 0)
                ajani = sum(
                    q for n, q in main.items() if n.startswith("Ajani, Nacatl Pariah")
                )
                if bombardment and ajani:
                    branch = "WBRG"
                    if "R" not in obs["source_colors"]:
                        checks.append(
                            "轰炸＋阿耶尼体系成立但普通红源缺失，核查施放路径；不自动归阿布赞"
                        )
                    if "U" in colors:
                        branch = None
                        checks.append(
                            "山姆红色体系另有独立蓝色用途，超出已确认分支边界"
                        )
                elif not bombardment and not ajani:
                    branch = colors if colors in {"WBG", "WUBG"} else None
                else:
                    branch = None
                    checks.append(
                        "只出现轰炸或阿耶尼，需核对整体体系；不按单一卡名定类"
                    )
            elif mode == "fog-engine":
                branch = (
                    "BG"
                    if main.get("Tangle")
                    and any(
                        main.get(n)
                        for n in ("Campfire", "Thorn of the Black Rose", "Crypt Rats")
                    )
                    and "B" in obs["ordinary_colors"]
                    else "UG"
                )
                if (
                    branch == "BG"
                    and colors == "UBG"
                    and _side.get("Hydroblast", 0) >= 4
                    and sum(main.get(card, 0) for card in (
                        "Black Dragon Gate", "Citadel Gate", "Cliffgate",
                        "Heap Gate", "Manor Gate", "Sea Gate",
                    )) >= 10
                ):
                    branch = "UBG"
                    reason.append("备牌满编 Hydroblast，且主牌至少十张可供蓝的五色门，归苏勒台 TurboFog")
            elif mode == "rhinos-engine":
                # Leyline Binding alone is not the Domain build. Preserve the
                # reviewed Scion + Guildpact plan versus ordinary four-color.
                if main.get("Scion of Draco") and main.get("Leyline of the Guildpact"):
                    branch = "domain"
            elif mode == "esper-persist-lessons":
                if colors == "WUBR" and esper_lesson_toolbox(row):
                    branch = "WUB"
                    reason.append(
                        "R02确认红色课程工具箱保留艾斯波留存；红色用途仍内部归档，不扩展到其他红色主体"
                    )
            target = policy.get("branches", {}).get(branch)
            if policy.get("preserve_compatible_subtype") and out["indicator"] == colors:
                # A strategy child such as Cosmogoyf is not interchangeable
                # with another child that happens to share its colors.
                target = out
            if target:
                out.update(target)
            else:
                checks.append(uncovered_branch)
        if policy.get("parent_names"):
            out.update(policy["parent_names"])
    # A previously reviewed strategy boundary, used as a review trigger rather
    # than an assertion that card-name presence is a universal sufficient rule.
    if fmt == "modern" and (
        parent == "prowess"
        or (parent == "burn" and row["identity"]["subtype_id"] == "mono-red-cutter")
    ):
        burn_cards = (
            "Cori-Steel Cutter",
            "Lava Spike",
            "Boltwave",
            "Lightning Bolt",
            "Lava Dart",
        )
        if all(main.get(n, 0) for n in burn_cards):
            target = registry["strategy_targets"].get("cutter-burn/" + colors)
            if target:
                out.update(target)
                reason.append(
                    "介刀之外具备完整直伤计划，沿已审烧／灵技边界提出归介刀烧；本份仍看完整构筑"
                )
                checks.append(
                    "烧／灵技边界：组件检索只是审阅触发，不是卡名出现一次即自动定类"
                )
    if fmt == "modern" and parent == "mono-black-eldrazi" and colors == "C":
        # Explicit reviewed proposal, not a generated colour-name combination.
        if not all(
            main.get(n) for n in ("Urza's Mine", "Urza's Tower", "Urza's Power Plant")
        ):
            target = registry["strategy_targets"].get("colorless-eldrazi-ramp")
            if target:
                out.update(target)
                reason.append(
                    "未发现独立黑色施放计划，且不是Tron三地体系；沿Owner已确认独立父类无色奥札奇 / Colorless Eldrazi Ramp"
                )
                checks.append("无色奥札奇／黑奥札奇边界：核对整体加速计划")
    if fmt == "legacy" and parent == "mono-red-prison" and colors == "WR":
        # A review trigger for the whole Stoneforge/equipment + Moon/Chalice
        # shell, not a universal Stoneforge-presence classifier.
        equipment = ("Kaldra Compleat", "Meteor Sword")
        if (
            main.get("Stoneforge Mystic")
            and any(main.get(n) for n in equipment)
            and main.get("Chalice of the Void")
            and any(main.get(n) for n in ("Blood Moon", "Magus of the Moon"))
            and main.get("Ancient Tomb")
        ):
            target = registry["strategy_targets"].get("boros-stoneblade")
            if target:
                out.update(target)
                reason.append(
                    "Q07确认Stoneforge Mystic／装备与红色锁构筑独立为红白曾哥剑父类；英文Boros Stoneblade已确认"
                )
                if uncovered_branch in checks:
                    checks.remove(uncovered_branch)
                checks.append(
                    "曾哥剑／锁／主动权边界：新成员仍须审阅完整构筑，不因组件检索自动视为已同意"
                )
    if fmt == "pauper" and parent in {"naya-gates", "selesnya-gates"}:
        if all(
            main.get(n)
            for n in ("Battle Screech", "Lunarch Veteran", "Anointer Priest")
        ) and not any(
            main.get(n) for n in ("Tireless Tribe", "Inside Out", "Sneaky Snacker")
        ):
            target = registry["strategy_targets"].get("screech/" + colors)
            if target:
                out.update(target)
                reason.append(
                    "战呼铺场及进场回血构成整体计划，沿BG6／BJ已确认白绿战呼方向；不按单张战呼或门数量定类"
                )
                checks.append("战呼／门边界整体构筑复核")
    if not policy and colors != out["indicator"]:
        checks.append("内部用色与登记指示不同：核对家族边界，不据此自动改类")
    apply_registered_names(out, fmt, registry)
    return dict(
        candidate=deepcopy(out),
        reasons=reason or ["沿现有策略与名称；内部记色不自动改类"],
        review_checks=checks,
        policy=policy["mode"] if policy else "retain",
    )
