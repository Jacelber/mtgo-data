"""Read-only comparison of observed colors with the final registered identity."""
from __future__ import annotations

from pathlib import Path

from .mana_identity import DEFAULT_CONFIG, load_mana_identities

SYMBOLS = dict(zip(("white", "blue", "black", "red", "green"), "WUBRG"))
LEGACY_WARNING = "内部用色与登记指示不同：核对家族边界，不据此自动改类"


def review_palette(root: Path, format_id: str) -> dict[str, tuple[str, ...]]:
    """Use the approved leaf exactly. A missing child cannot inherit a parent's colors."""
    if not (root / DEFAULT_CONFIG).is_file():
        return {}
    entries = load_mana_identities(root).get(format_id, {})
    return {
        key: tuple("".join(group).upper() for group in (entry.colors, *entry.review_alternatives))
        for key, entry in entries.items() if entry.status == "approved"
    }


def _symbols(colors):
    if isinstance(colors, str) and colors in SYMBOLS:
        return {SYMBOLS[colors]}
    return {SYMBOLS.get(c, c) for c in colors}


def compare_colors(palette, parent, subtype, observation):
    """Keep payment diagnostics distinct from the policy-adjusted classification colors."""
    key = f"{parent}/{subtype}" if subtype else parent
    allowed = palette.get(key, ())
    obs = observation or {}
    actual = obs.get("colors")
    result = {"identity": key, "registered": allowed[0] if allowed else None,
              "allowed": list(allowed), "actual": actual, "evidence": []}
    if not allowed or not actual or obs.get("missing") or obs.get("unresolved"):
        return dict(result, state="incomplete", missing=obs.get("missing", []),
                    unresolved=obs.get("unresolved", []))
    if actual in allowed:
        return dict(result, state="match" if actual == allowed[0] else "allowed")

    expected = set(allowed[0]) - {"C"}
    used = set(actual) - {"C"}
    extra, absent = used - expected, expected - used
    for use in (*obs.get("contributions", []), *obs.get("extra_uses", [])):
        difference = extra & _symbols(use.get("colors", ()))
        if difference:
            result["evidence"].append({
                "card": use["card"], "zone": use["zone"], "quantity": use.get("quantity"),
                "colors": "".join(c for c in "WUBRG" if c in difference),
            })
    return dict(result, state="mismatch", extra="".join(c for c in "WUBRG" if c in extra),
                absent="".join(c for c in "WUBRG" if c in absent))


def inspect_result(palette, result):
    if result.status != "classified":
        return None
    observation = (result.identity_diagnostics or {}).get("observation")
    return compare_colors(palette, result.archetype_id, result.subtype_id, observation)


def review_rows(records, checks):
    """Enrich the Web copy only, preserving the original submission and its digest."""
    enriched = []
    for row in records:
        check = checks.get(row["source_locator"])
        if not check:
            enriched.append(row)
            continue
        reasons = [r for r in row["priority_reasons"] if r != LEGACY_WARNING]
        # Missing data has its own queue. It is not a finding about the classification.
        if check["state"] == "mismatch":
            reasons.append("color_mismatch")
        enriched.append(dict(row, color_review=check, priority_reasons=reasons))
    return enriched


def review_counts(records):
    return {
        "unknown": sum((r.get("classification", {}).get("status") or r.get("classification_status"))
                       == "unknown" for r in records),
        **{state: sum(r.get("color_review", {}).get("state") == state for r in records)
           for state in ("mismatch", "incomplete", "allowed")},
    }
