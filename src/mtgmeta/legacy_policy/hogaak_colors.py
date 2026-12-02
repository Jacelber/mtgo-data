"""Role-based colors for the reviewed Hogaak branch, never a pure-UB default."""

from .colors import card_fact

BRANCH = "w44-dimir-hogaak"
BRANCHES = {BRANCH, "ew-dimir-hogaak-mockingbird", "reviewed-hogaak-tempo-mockingbird", "reviewed-hogaak-tempo-manipulator"}


def applies(result):
    return (
        result.status == "classified"
        and result.archetype_id == "dimir-tempo"
        and any(m.rule_id in BRANCHES for m in result.top_priority_matches)
    )


def audit_color(rules, main, side):
    # Preserve the reviewed sideboard use, rather than globally making Silence
    # neutral. A different zone or unsupported Forest plan gets no exception.
    free_silence = (
        not main.get("Reverent Silence", 0)
        and 0 < side.get("Reverent Silence", 0) <= 2
        and main.get("Bayou", 0) >= 1
        and main.get("Dryad Arbor", 0) >= 1
        and main.get("Misty Rainforest", 0) + main.get("Verdant Catacombs", 0) >= 8
    )
    free_once = (
        main.get("Once Upon a Time", 0) == 1
        and not side.get("Once Upon a Time", 0)
        and not any(
            "G" in (card_fact(card).get("produced_mana") or ())
            for card in set(main) | set(side)
        )
    )
    from ..classifier_cards import deck_colors, ColorUse
    from .color_uses import scoped_uses
    overrides, _ = scoped_uses('dimir-tempo', main, side)
    for zone, counts in [('main', main), ('side', side)]:
        if counts.get('Hogaak, Arisen Necropolis'):
            overrides[zone, 'Hogaak, Arisen Necropolis'] = ColorUse(
                'reviewed Hogaak convoke/delve black role', paid_colors=frozenset('B'))
        if free_once and counts.get('Once Upon a Time'):
            overrides[zone, 'Once Upon a Time'] = ColorUse('reviewed free Once Upon a Time', mode='noncast')
        if free_silence and zone == 'side' and counts.get('Reverent Silence'):
            overrides[zone, 'Reverent Silence'] = ColorUse('reviewed free sideboard Silence', mode='noncast')
    payment = deck_colors(main, side, overrides=overrides)
    colors = set(payment.colors)
    evidence = {c.card: list(c.colors) for c in payment.contributions}
    issues = list(payment.missing) + list(payment.unresolved_uses)
    extra = colors - {"blue", "black"}
    if issues:
        subtype, label = None, None
    elif not extra:
        subtype, label = "dimir", "纯蓝黑"
    elif len(extra) == 1:
        subtype, label = {
            "green": ("sultai", "混绿"),
            "red": ("grixis", "混红"),
            "white": ("esper", "混白"),
        }[next(iter(extra))]
    else:
        subtype, label = "multicolor", "多色"
    return {
        "subtype": subtype,
        "subtypeName": label,
        "colors": sorted(colors),
        "evidence": evidence,
        "issues": issues,
        "reverentSilenceFreeRole": free_silence,
    }
