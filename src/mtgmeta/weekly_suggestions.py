"""Read-only proposals for the private weekly review, never classifier inputs."""
from datetime import date, timedelta
import json

from .classifier import _condition_evidence, classify_deck, condition_matches, classifier_digest
from .classifier_features import augment_semantic_counts
from .config import load_rule_set
from .deck import deck_to_counts
from .rules import AnyCondition
from .weekly_review import _name_authority


def _status(row):
    return row.get("classification", {}).get("status") or row.get("classification_status")


def _target(row):
    return _status(row) in ("unknown", "conflict") or (
        _status(row) == "classified" and (row.get("color_review") or {}).get("state") == "mismatch"
    )


def _identity(row):
    item = row.get("identity") or {}
    return item.get("parent_id"), item.get("subtype_id")


def _distance(conditions, main, side):
    """Count missed conditions, preferring independent positive evidence on ties."""
    misses = hits = 0
    for condition in conditions:
        if isinstance(condition, AnyCondition):
            gaps, evidence = min(_distance(option, main, side) for option in condition.alternatives)
            misses += gaps
            hits -= evidence
        else:
            fact = _condition_evidence(condition, main, side)
            if condition.card.startswith("__"):
                # Mana sources can rule out a build, but never establish its strategy.
                if not condition_matches(fact):
                    misses += 2
                continue
            if not condition_matches(fact):
                misses += 1
            elif (fact.exact_count or fact.min_count or 0) > 0:
                hits += 1
    return misses, -hits


def _candidates(rules, row, main, side):
    if _status(row) == "conflict":
        # Never recommend an overridden match just because it shared more cards.
        matches = classify_deck(rules, row).top_priority_matches
        return {(m.archetype_id, m.subtype_id): (0, -len(m.evidence)) for m in matches}
    if rules.semantic_features:
        main, side = augment_semantic_counts(main, side, rules.semantic_features)
    found = {}
    for parent in rules.recognition_archetypes or rules.archetypes:
        for rule in parent.rules:
            score = _distance(parent.conditions + rule.conditions, main, side)
            if score[0] <= 1 and score[1] <= -2:
                key = parent.id, rule.subtype_id
                found[key] = min(score, found.get(key, score))
    return found


def _history(root, fmt, week, digest):
    """Only use earlier, same-format snapshots with compatible labels."""
    start = date.fromisoformat(week + "-1")
    for offset in range(1, 13):
        previous = (start - timedelta(weeks=offset)).strftime("%G-W%V")
        path = root / "stats" / fmt / "mtgo/top8" / (previous + ".json")
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if (data.get("format"), data.get("week"), data.get("classifier_digest")) != (fmt, previous, digest):
            continue
        for event in data["events"]:
            for item in event["placements"]:
                deck = item.get("exact_deck")
                if deck and _identity(item)[0]:
                    yield _identity(item), deck_to_counts(deck)


def _overlap(a, b):
    return sum(min(n, b.get(name, 0)) for name, n in a.items())


def _closest(main, side, peers):
    by_class = {}
    for key, (other, board) in peers:
        shared = _overlap(main, other)
        # Do not treat a strict subset of a larger deck as the same build.
        if shared < max(sum(main.values()), sum(other.values())) - 12:
            continue
        score = shared, _overlap(side, board)
        by_class[key] = max(score, by_class.get(key, score))
    return by_class


def _pick(row, candidates, close):
    if _status(row) == "conflict":
        close = {key: score for key, score in close.items() if key in candidates}
    if close:
        best = max(close.values())
        leaders = [key for key, score in close.items() if score == best]
        if len(leaders) == 1 and (best[0] >= 56 or leaders[0] in candidates):
            return leaders[0]
    if candidates:
        best = min(candidates.values())
        leaders = [key for key, score in candidates.items() if score == best]
        if len(leaders) == 1:
            return leaders[0]
    return None


def suggest(root, fmt, week, classifier, rows):
    """Return labels separately from records. Unresolved builds need Codex's deck review."""
    if not any(_target(r) for r in rows):
        return {}
    rules = load_rule_set(root / classifier["rules_path"])
    if rules.format != fmt or classifier_digest(rules) != classifier["subject_digest"]:
        raise ValueError("Suggestions must use the classification snapshot's own rule set")
    names = _name_authority(root, fmt)
    usable = [(r, deck_to_counts(r)) for r in rows if r.get("main_deck")
              and r.get("sideboard") is not None and _status(r) in ("classified", "unknown", "conflict")]
    peers = [(_identity(r), deck) for r, deck in usable
             if _status(r) == "classified" and _identity(r) in names
             and (r.get("color_review") or {}).get("state") not in {"mismatch", "incomplete"}]
    if any(_status(r) in {"unknown", "conflict"} for r, _ in usable):
        peers.extend((key, deck) for key, deck in _history(root, fmt, week, classifier["subject_digest"])
                     if key in names)
    labels = {}
    for row, (main, side) in usable:
        if not _target(row):
            continue
        ref = row["reference"]
        if _status(row) == "unknown" and sum(main.values()) == 60 and not side:
            labels[ref] = "保留 Unknown"
            continue
        if _status(row) == "classified":
            # A different palette alone does not justify changing the archetype.
            labels[ref] = names.get(_identity(row), {}).get("chinese")
            continue
        candidates = _candidates(rules, row, main, side)
        choice = _pick(row, candidates, _closest(main, side, peers))
        labels[ref] = names.get(choice, {}).get("chinese")
    return labels
