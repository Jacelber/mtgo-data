"""Compare a weekly candidate only with identities bound to the live Pages package."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from mtgmeta.classifier import classifier_digest, classify_deck
from mtgmeta.classifier_cards import use_card_facts
from mtgmeta.config import load_rule_set
from mtgmeta.melee.classification import _adapt_decklist
from mtgmeta.mtgo import publication
from mtgmeta.mtgo.landing_screening import deck_fingerprint
from mtgmeta.reports import REPORT_FILENAMES, _deck_id
from tools.delivery import packages
from tools.pages_writer import context

TARGET = "Jacelber/mtgo-data"


def read(path):
    return json.loads(path.read_bytes())


def current_release(archive, pages):
    archive.private()
    state, _ = archive.load_state()
    current = state["current"]
    if not current or state["pending"] or current["health"] != "passed":
        raise ValueError("No confirmed, stable production deployment")
    live = pages.current(expected=current["remote"]["deployment_id"])
    if not live or live["state"] != "success":
        raise ValueError("Cannot verify the active Pages deployment")
    return current


def identity(status, parent, subtype):
    if status == "unknown" and parent in (None, "unknown") and subtype is None:
        return {"status": status, "parent_id": None, "subtype_id": None}
    if status != "classified" or not parent or parent == "unknown":
        raise ValueError("Missing or inconsistent published identity")
    return {"status": status, "parent_id": parent, "subtype_id": subtype}


def melee_rows(directory, fmt):
    seen = set()
    for event in read(directory / "index.json")["events"]:
        event_id = str(event["event_id"])
        if not event_id.isdigit() or event_id in seen:
            raise ValueError(f"Invalid or duplicate Melee event {event_id}")
        seen.add(event_id)
        document = read(directory / "events" / event_id / "decks.json")
        if document["format"] != fmt or str(document["event_id"]) != event_id:
            raise ValueError(f"Melee event mismatch: {event_id}")
        for row in document["decks"]:
            classification = row["classification"]
            decklist = row["decklist"]
            if (classification["status"] == "unavailable"
                    and decklist["status"] in {"missing", "unavailable"}):
                continue
            deck, errors = _adapt_decklist(decklist)
            if errors or decklist["status"] != "submitted" or decklist["game_format"] != fmt:
                raise ValueError(f"Cannot match submitted deck in Melee {event_id}")
            before = identity(classification["status"], classification["archetype_id"],
                              classification["subtype_id"])
            yield f"melee:{fmt}:{event_id}:{row['participant_id']}", row["final_rank"], deck, before


def mtgo_results(binding, fmt):
    # Private reports are usable only when the deployed meta.json pins their exact bytes.
    for report, filename in REPORT_FILENAMES.items():
        relative = f"reports/{fmt}/mtgo/{filename}"
        path = ROOT / relative
        if not path.is_file():
            continue
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != binding["artifacts"].get(relative):
            continue
        for row in json.loads(content)["records"]:
            if report == "unknown_decks":
                before = identity("unknown", None, None)
            else:
                selected = row["selected"]
                before = identity("classified", selected["archetype_id"], selected["subtype_id"])
            yield (str(row["event_id"]), row["deck_id"]), before


def mtgo_displayed(directory):
    # A parent-level representative establishes only the parent when it has children.
    for entry in read(directory / "top8/index.json")["weeks"]:
        week = read(directory / "top8" / packages.safe_name(entry["file"]))
        for event in week["events"]:
            for slot in event["placements"]:
                if slot["deck_status"] == "missing":
                    continue
                deck = slot["exact_deck"]
                result = slot["identity"]
                yield (str(event["event_id"]), slot["rank"], deck["player"],
                       deck_fingerprint({**deck, "side_deck": deck["sideboard"]}),
                       result["parent_id"], result["subtype_id"], True)
        bases = read(directory / "top8" / packages.safe_name(entry["comparison_bases_file"]))
        for key, base in bases["identities"].items():
            parent, _, subtype = key.partition("/")
            deck = base["average_deck"]["medoid"]
            if deck:
                yield (str(deck["event_id"]), deck["final_rank"], deck["player"],
                       deck_fingerprint(deck), parent, subtype or None, bool(subtype))
    for period in read(directory / "index.json")["ranges"]:
        document = read(directory / packages.safe_name(period["decks_file"]))
        for group in document["decks"].values():
            for item in [group, *group.get("subtypes", [])]:
                for deck in (item["best_deck"], item["average_deck"]["medoid"]):
                    if deck:
                        yield (str(deck["event_id"]), deck["final_rank"], deck["player"],
                               deck_fingerprint(deck), group["archetype_id"], item.get("id"), item is not group)


def mtgo_rows(directory, fmt):
    binding = read(directory / "meta.json")["publication"]
    scope, events = publication._resolve_scope(ROOT, fmt, through_week=binding["week"])
    if scope.subject_digest != binding["scope_digest"]:
        raise ValueError("Retained MTGO inputs do not match the deployed event scope")
    decks = {}
    by_rank = {}
    for _, event in events:
        event_id = str(event["event_id"])
        if event_id not in scope.event_ids:
            continue
        for index, deck in enumerate(event["players"]):
            key = (event_id, _deck_id(event_id, index, deck))
            position = (event_id, int(deck["final_rank"]))
            if key in decks or position in by_rank:
                raise ValueError(f"Ambiguous MTGO deck at {position}")
            decks[key] = deck
            by_rank[position] = key

    results = {}
    for key, before in mtgo_results(binding, fmt):
        if key not in decks or results.setdefault(key, before) != before:
            raise ValueError(f"Unmatched or inconsistent published MTGO result: {key}")

    hierarchy = read(directory / "archetype_hierarchy.json")
    parents_with_children = {row["id"] for row in hierarchy["parents"] if row["subtype_ids"]}
    partial = {}
    for event_id, rank, player, cards, parent, subtype, exact in mtgo_displayed(directory):
        key = by_rank.get((event_id, int(rank)))
        if key is None:
            raise ValueError(f"Unmatched MTGO placement: {event_id} #{rank}")
        deck = decks[key]
        if (deck.get("player", deck.get("name", "?")) != player or
                deck_fingerprint({**deck, "side_deck": deck["sideboard"]}) != cards):
            raise ValueError(f"Published MTGO deck differs: {event_id} #{rank}")
        before = identity("unknown" if parent == "unknown" else "classified", parent, subtype)
        known = results.get(key) or partial.get(key)
        if known and known["parent_id"] != before["parent_id"]:
            raise ValueError(f"Inconsistent published parent: {key}")
        if not exact and parent in parents_with_children:
            partial[key] = {"status": "classified", "parent_id": parent}
            continue
        if results.setdefault(key, before) != before:
            raise ValueError(f"Inconsistent published MTGO identity: {key}")

    for key, deck in decks.items():
        event_id, deck_id = key
        before = results.get(key) or partial.get(key)
        yield f"mtgo:{fmt}:{event_id}:{deck_id}", deck["final_rank"], deck, before


def compare(site, fmt, rules):
    formats = [item for item in read(site / "stats/catalog.json")["formats"] if item["id"] == fmt]
    if len(formats) != 1 or rules.format != fmt:
        raise ValueError("Missing or inconsistent candidate and production format")
    available = {p["id"] for p in formats[0]["products"] if p["available"]}
    records = set()
    changes = []
    gaps = []
    for product, source, rows in (("mtgo-statistics", "mtgo", mtgo_rows),
                                  ("tabletop-major-events", "melee", melee_rows)):
        if product not in available:
            continue
        for record, rank, deck, before in rows(site / "stats" / fmt / source, fmt):
            if record in records:
                raise ValueError(f"Duplicate published deck: {record}")
            records.add(record)
            locator = {"record_id": record, "rank": rank}
            if before is None:
                gaps.append({**locator, "reason": "no_published_individual_result"})
                continue
            if "subtype_id" not in before:
                gaps.append({**locator, "reason": "published_parent_only"})
            result = classify_deck(rules, deck)
            after = {"status": result.status, "parent_id": result.archetype_id,
                     "subtype_id": result.subtype_id}
            if any(after[field] != value for field, value in before.items()):
                changes.append({**locator, "before": before, "after": after,
                                "candidate_rule": result.selected_rule_id})
    if not records:
        raise ValueError("No deployed decks found for this format")
    status = "changes_to_review" if changes else "no_change"
    return {"format": fmt, "candidate": classifier_digest(rules),
            "status": "incomplete" if gaps else status,
            "total": len(records), "fully_compared": len(records) - len(gaps),
            "gaps": gaps, "changes": changes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9-]*", args.format):
        parser.error("Invalid format")
    publication.require_private_output(ROOT, args.output)
    publication.require_private_output(ROOT, args.cache / "product.tar.gz")
    if args.output.exists():
        parser.error("Use a new private result path")
    archive, pages = context(TARGET)
    current = current_release(archive, pages)
    package = current["package"]
    if not re.fullmatch(r"pages-[0-9a-f]{64}", package):
        raise ValueError("Invalid deployed package identifier")
    cached = args.cache / package
    if not cached.exists():
        archive.retrieve(package, cached, target=TARGET)
    manifest = read(cached / "manifest.json")
    if manifest["id"] != package:
        raise ValueError("Cache does not contain the current release")
    rules = load_rule_set(ROOT / "my_archetypes" / f"{args.format}.yaml")
    with tempfile.TemporaryDirectory() as tmp, use_card_facts(rules.facts):
        site = Path(tmp) / "published"
        packages.extract(cached / "product.tar.gz", manifest, site, target=TARGET)
        result = compare(site, args.format, rules)
    if current != current_release(archive, pages):
        raise ValueError("Deployment changed during comparison")
    result["deployment"] = current
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(f"{result['status']}  fully compared {result['fully_compared']}/{result['total']}, "
          f"changes {len(result['changes'])}, gaps {len(result['gaps'])}")


if __name__ == "__main__":
    main()
