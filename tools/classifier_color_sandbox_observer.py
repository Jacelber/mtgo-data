"""Compatibility adapter for historical replay; uses the production observer."""
from pathlib import Path
from mtgmeta.config import load_rule_set
from mtgmeta.color_policy import ColorContext

def configure(source_root, review_root=None):
    global observers, F
    root = Path(source_root)
    observers = {}
    for fmt in ['modern', 'standard', 'pioneer', 'pauper', 'legacy']:
        rules = load_rule_set(root / 'my_archetypes' / (fmt + '.yaml'))
        context = rules.color_context or ColorContext(rules, root)
        observers[fmt] = context.observer
    F = observers['modern'].facts

def observe(row):
    return observers[row['format']].observe(row)
