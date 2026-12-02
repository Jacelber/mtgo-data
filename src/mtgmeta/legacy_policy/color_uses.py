"""Existing Legacy use exceptions, evaluated by the shared payment engine.

This module supplies scoped roles only. It does not parse casting costs, resolve
hybrids or decide which spell faces exist. Those are shared semantics.
"""

from ..classifier_cards import ColorUse, _mana_support, payment_capacity, deck_colors
from .card_data import shared_card


def scoped_uses(parent, main, side):
    from .colors import FREE, TARGETS, ABILITIES

    cards = set(main) | set(side)
    facts = [(shared_card(n), main.get(n, 0) + side.get(n, 0)) for n in cards]
    facts = [(f, q) for f, q in facts if f is not None and q]
    capacity = payment_capacity(facts)
    fixed = {c: [] for c in 'WUBRG'}
    for fact, qty in facts:
        for color in _mana_support([(fact, qty)]):
            fixed[color].append(fact.key)
    overrides = {}
    independent_green = False
    if 'Force of Vigor' in cards:
        ordinary_main = {n: q for n, q in main.items() if n not in set(FREE) | TARGETS | {'Force of Vigor'}}
        independent_green = 'green' in deck_colors(ordinary_main, {}).colors
    for zone, counts in [('main', main), ('side', side)]:
        for name, qty in counts.items():
            if not qty or shared_card(name) is None:
                continue
            neutral = None
            if name in FREE:
                neutral = FREE[name]
            elif name == 'Chaos Defiler' and parent in {'painter-combo', 'blue-artifacts', 'sewers'}:
                neutral = 'reviewed painter/welding direct-entry target'
            elif name == 'Ashen Rider' and zone == 'side' and not fixed['W']:
                neutral = 'sideboard direct-entry target without ordinary white support'
            elif name in TARGETS and ('reanimator' in parent or any(main.get(n, 0) >= 3 for n in ['Show and Tell', 'Natural Order', 'Portent of Calamity'])):
                neutral = 'reviewed structural direct-entry target'
            elif name in {'Leyline of the Void', 'Mindbreak Trap', 'Ravenous Trap', 'Archive Trap'} and zone == 'side':
                neutral = 'reviewed free sideboard tool'
            elif name == 'Force of Vigor' and not independent_green:
                neutral = 'reviewed free Force of Vigor without independent main green plan'
            if neutral:
                overrides[zone, name] = ColorUse(neutral, mode='noncast')
                continue
            extra = set()
            if parent in {'blue-post', 'green-post', 'simic-post'} and main.get('Portent of Calamity', 0) >= 3:
                extra |= capacity & {'U'}
            if parent in {'tron', 'blue-tron'} or parent.endswith('-tron'):
                extra |= capacity
            abilities = set()
            reason = 'reviewed family payment capability'
            if name in ABILITIES:
                color, reason = ABILITIES[name]
                if name != 'Boseiju, Who Endures' or any(n != name for n in fixed['G']):
                    abilities.add(color)
            if extra or abilities:
                overrides[zone, name] = ColorUse(reason, support=frozenset(extra), abilities=frozenset(abilities))
    return overrides, fixed


def shared_audit(parent, main, side):
    from ..classifier_cards import deck_colors, COLOR_NAMES
    from .colors import ordered, colorname

    overrides, fixed = scoped_uses(parent, main, side)
    result = deck_colors(main, side, overrides=overrides)
    letters = {name: letter for letter, name in COLOR_NAMES.items()}
    evidence = [
        dict(card=row.card, zone=row.zone, quantity=row.quantity, color=letters[color],
             sources=fixed[letters[color]], use=row.reason)
        for row in result.contributions for color in row.colors
    ]
    colors = ordered({letters[c] for c in result.colors})
    return dict(colors=colors, colorName=colorname(colors), evidence=evidence,
                sources=fixed, excluded={r.card: r.reason for r in result.contributions if not r.colors},
                issues=list(result.missing) + list(result.unresolved_uses),
                payment_issues=list(result.payment_issues),
                yorion=bool(side.get('Yorion, Sky Nomad')))
