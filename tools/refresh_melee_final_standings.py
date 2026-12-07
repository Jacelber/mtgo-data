"""Refresh official final ranks without recollecting decklists or match results."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mtgmeta.melee.client import HTML_HEADERS, POST_HEADERS, MATCH_COLUMNS, STANDINGS_COLUMNS, _datatables_body, _completed_rounds
from mtgmeta.melee.config import load_melee_event_registry
from mtgmeta.melee.parser import SourceArtifact, _real_player
from mtgmeta.melee.privacy import minimize_source_response
from mtgmeta.melee.stats import apply_final_standings, statistics_document_bytes
from mtgmeta.melee.publish import _descriptor


def refresh(root, event_id, *, reviewed_semifinals=False, owner_final_440878=False):
    if owner_final_440878 and (event_id != "440878" or not reviewed_semifinals):
        raise ValueError("The Owner final result requires event 440878 and reviewed Semifinals")
    if reviewed_semifinals and event_id not in {
        "405588", "471573", "470109", "405591", "480317", "414849", "440878", "471980", "494986",
    }:
        raise ValueError("The reviewed Semifinals supplement is not approved for this event")
    definition = load_melee_event_registry(root / "configs/melee_events.yaml").require_fetchable(event_id)
    event_path = root / "data" / definition.format / "melee/events" / f"{event_id}.json"
    event_bytes = event_path.read_bytes()
    event = json.loads(event_bytes)
    # The retained tournament predates the playoffs. Refresh only this small
    # metadata response and official standings, keeping Swiss/decks unchanged.
    fetched_at = datetime.now(timezone.utc)
    snapshot = root / "data_raw/melee" / event_id / fetched_at.strftime("final-%Y%m%dT%H%M%S%fZ")
    snapshot.mkdir(parents=True, exist_ok=False)
    evidence = {"operation": "refresh-final-standings", "event_id": event_id,
                "event_sha256": hashlib.sha256(event_bytes).hexdigest(),
                "fetched_at": fetched_at.isoformat(), "responses": [], "complete": False}

    pages = {}

    def source(request, resource_type, filename, page=1, source_round_id=None):
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read(32 * 1024 * 1024 + 1)
        if len(body) > 32 * 1024 * 1024:
            raise ValueError("Final standings response exceeded the source limit")
        artifact = SourceArtifact(request_id=resource_type, resource_type=resource_type,
            page=page, url=request.full_url, path=filename,
            expected_content_type="html" if resource_type == "tournament" else "json",
            sha256=hashlib.sha256(body).hexdigest(), bytes=len(body),
            method=request.get_method(), source_round_id=source_round_id)
        minimized = minimize_source_response(body, artifact, event_id=event_id)
        pages[filename] = minimized.page
        target = snapshot / filename
        target.write_bytes(minimized.body)
        evidence["responses"].append({"path": target.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(minimized.body).hexdigest(),
            "source_sha256": artifact.sha256, "resource_type": resource_type,
            "source_round_id": source_round_id, "page": page})
        (snapshot / "refresh.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        return body

    tournament_body = source(urllib.request.Request(definition.url, headers=HTML_HEADERS),
                             "tournament", "tournament.json")
    rounds = [{"source_round_id": identifier, "label": label}
              for identifier, label in _completed_rounds(tournament_body)]
    evidence["completed_rounds"] = rounds
    source_label = "Semifinals" if reviewed_semifinals else "Finals"
    finals = [item for item in rounds if item["label"].casefold() == source_label.casefold()]
    if len(finals) != 1:
        raise ValueError(f"{event_id}: no unique completed official Finals round")
    round_id = finals[0]["source_round_id"]
    retained_ranks = {item["participant_id"]: item["rank"] for item in event["standings"]}
    unranked = sorted(item["id"] for item in event["participants"]
                      if item["status"] == "disqualified" and retained_ranks[item["id"]] is None)
    identities = {item["source_id"]: item["id"] for item in event["participants"]
                  if item["id"] not in unranked}
    ranks = {}
    total = None
    start = 0
    while total is None or start < total:
        request = urllib.request.Request("https://melee.gg/Standing/GetRoundStandings",
            data=_datatables_body(STANDINGS_COLUMNS, start, round_id=round_id),
            headers=POST_HEADERS, method="POST")
        payload = json.loads(source(request, "standings", f"standings-{start:04d}.json",
                                    page=start // 25 + 1, source_round_id=round_id))
        count = payload["recordsTotal"]
        if type(count) is not int or not 0 < count <= 5000 or (total is not None and total != count):
            raise ValueError("Official standings count changed or exceeded the supported scope")
        total = count
        rows = payload["data"]
        if not rows:
            raise ValueError("Official standings page is incomplete")
        for row in rows:
            source_id, _, _ = _real_player(row["Team"], "standing.Team")
            rank = row["Rank"]
            if type(rank) is not int or rank < 1 or source_id in ranks:
                raise ValueError("Invalid or repeated official ranking")
            ranks[source_id] = rank
        start += len(rows)
        if start < total:
            time.sleep(0.25)
    if identities.keys() != ranks.keys():
        raise ValueError("Official final standings must match all ranked retained participants exactly")
    selected = {identities[key]: ranks[key] for key in identities}
    if len(set(selected.values())) != len(selected):
        raise ValueError("Official final ranks are not unique")
    result = {"event_id": event_id, "source_url": definition.url,
        "source_round_id": round_id, "source_round_label": source_label,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "event_sha256": hashlib.sha256(event_bytes).hexdigest(), "ranks": selected,
        "unranked_participant_ids": unranked, "raw_artifacts": evidence["responses"]}
    if reviewed_semifinals:
        context = deepcopy(event)
        # Only missing playoff context is fetched. These review objects are
        # saved in the supplement; the retained normalized Swiss event stays fixed.
        for label, expected in (("Quarterfinals", 4), ("Semifinals", 2), ("Finals", 1)):
            existing_rounds = {r["id"] for r in context["rounds"]
                               if r["source_label"] == label and r["stage"] == "playoff"}
            existing = [m for m in context["matches"] if m["round_id"] in existing_rounds]
            if len(existing) == expected:
                continue
            if existing:
                raise ValueError("Partial retained playoff context requires explicit repair")
            candidates = [r for r in rounds if r["label"] == label]
            if len(candidates) != 1:
                raise ValueError(f"Missing unique completed {label}")
            rid = candidates[0]["source_round_id"]
            filename = f"matches-{rid}.json"
            request = urllib.request.Request(f"https://melee.gg/Match/GetRoundMatches/{rid}",
                data=_datatables_body(MATCH_COLUMNS, 0), headers=POST_HEADERS, method="POST")
            payload = json.loads(source(request, "matches", filename, source_round_id=rid))
            if payload["recordsTotal"] != expected or len(pages[filename].matches) != expected:
                raise ValueError(f"Incomplete decisive {label}")
            from mtgmeta.melee.normalize import _source_result
            context["rounds"].append({"id": rid, "source_label": label, "stage": "playoff"})
            for match in pages[filename].matches:
                resolved = _source_result(match, definition)
                if resolved is None or not resolved[0]:
                    raise ValueError(f"Unresolved played {label} result")
                context["matches"].append({"id": match.source_match_id, "round_id": rid,
                    "competitors": [{"participant_id": identities[c["source_participant_id"]],
                        "result_type": c["result_type"]} for c in resolved[1]]})
        supplement_from_semifinals(result, context, owner_final_440878=owner_final_440878)
        result["playoff_results"] = [m for m in context["matches"] if m not in event["matches"]]
    evidence["complete"] = True
    (snapshot / "refresh.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    destination = event_path.parent.parent / "final_standings" / f"{event_id}.json"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"event_id": event_id, "participants": len(selected), "path": str(destination)}


def supplement_from_semifinals(result, event, *, owner_final_440878=False):
    """Apply the reviewed event exception using identities and retained playoff results."""
    ranks = result["ranks"]
    if (len(ranks) + len(result.get("unranked_participant_ids", [])) != len(event["participants"])
            or set(ranks.values()) != set(range(1, len(ranks) + 1))):
        raise ValueError("Semifinals ranks must cover all retained participants exactly once")
    rounds = {r["source_label"]: r["id"] for r in event["rounds"] if r["stage"] == "playoff"}
    matches = {label: [m for m in event["matches"] if m["round_id"] == rounds.get(label)]
               for label in ("Quarterfinals", "Semifinals", "Finals")}
    owner_result = None
    if owner_final_440878:
        if event.get("metadata", {}).get("event_id") != "440878":
            raise ValueError("The Owner final result is approved only for event 440878")
        winners = {c["participant_id"] for m in matches["Semifinals"] for c in m["competitors"]
                   if c["result_type"] == "played_win"}
        alex = [p["id"] for p in event["participants"]
                if p["display_name"].strip().casefold() in {"alex von stange", "alexander von stange"}]
        if len(alex) != 1 or len(winners) != 2 or alex[0] not in winners:
            raise ValueError("Owner final winner must be a unique retained semifinal winner")
        loser = next(p for p in winners if p != alex[0])
        if matches["Finals"]:
            if (len(matches["Finals"]) != 1
                    or {c["participant_id"] for c in matches["Finals"][0]["competitors"]
                        if c["result_type"] == "played_win"} != {alex[0]}):
                raise ValueError("Retained Finals result contradicts the Owner-reviewed winner")
        else:
            # A review object for rank resolution, never a fabricated source match.
            matches["Finals"] = [{"id": None, "competitors": [
                {"participant_id": alex[0], "result_type": "played_win"},
                {"participant_id": loser, "result_type": "played_loss"},
            ]}]
        owner_result = {"winner_participant_id": alex[0], "loser_participant_id": loser,
                        "score": "2-0", "source": "owner_review",
                        "reviewed_on": "2026-10-26",
                        "reason": "Owner confirmed Alex von Stange won the completed final 2-0 while the official pairing was not updated."}
    for label, count in (("Quarterfinals", 4), ("Semifinals", 2), ("Finals", 1)):
        if len(matches[label]) != count or any(
                sorted(c["result_type"] for c in m["competitors"]) != ["played_loss", "played_win"]
                for m in matches[label]):
            raise ValueError(f"Incomplete decisive {label} results")
    def players(label, outcome=None):
        return {c["participant_id"] for m in matches[label] for c in m["competitors"]
                if outcome is None or c["result_type"] == outcome}
    if (players("Quarterfinals") != {p for p, rank in ranks.items() if rank <= 8}
            or players("Quarterfinals", "played_win") != players("Semifinals")
            or players("Semifinals", "played_win") != players("Finals")
            or players("Semifinals", "played_loss") != {p for p, rank in ranks.items() if rank in (3, 4)}
            or players("Finals") != {p for p, rank in ranks.items() if rank in (1, 2)}):
        raise ValueError("Semifinals standings do not agree with the retained playoff bracket")
    result["base_ranks"] = dict(ranks)
    for competitor in matches["Finals"][0]["competitors"]:
        ranks[competitor["participant_id"]] = 1 if competitor["result_type"] == "played_win" else 2
    result["method"] = "reviewed_semifinals_with_final_result"
    result["decisive_match_id"] = matches["Finals"][0]["id"]
    result["note"] = {
        "zh": "最终排名根据官方半决赛排名及决赛结果补齐；冠亚军按决赛结果确定，第 3 名起沿用半决赛排名。",
        "en": "Final standings supplemented from official semifinal standings and the final result. First and second follow the final result; places 3 onward retain the semifinal standings.",
    }
    if owner_result:
        result["method"] = "reviewed_semifinals_with_owner_final_result"
        result["reviewed_final_result"] = owner_result
        result["note"] = {
            "zh": "最终排名根据官方半决赛排名及用户确认的决赛结果补齐：Alex von Stange 以 2–0 获胜并夺冠；亚军为另一位决赛选手，第 3 名起沿用半决赛排名。官方决赛对阵尚未更新。",
            "en": "Final standings supplemented from official semifinal standings and the Owner-confirmed final: Alex von Stange won 2–0. The other finalist is second; places 3 onward retain the semifinal standings. The official final pairing has not been updated.",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--event-id", required=True)
    parser.add_argument("--reviewed-semifinals", action="store_true", help="Apply the event-specific Owner-approved semifinal ranking supplement")
    parser.add_argument("--owner-final-440878", action="store_true", help="Use the explicitly reviewed Alex von Stange 2-0 final for event 440878")
    parser.add_argument("--materialize", action="store_true", help="Use the saved official source; perform no network requests")
    args = parser.parse_args()
    ROOT = args.root.resolve()
    if args.materialize:
        definition = load_melee_event_registry(ROOT / "configs/melee_events.yaml").require_fetchable(args.event_id)
        directory = ROOT / "stats" / definition.format / "melee/events" / args.event_id
        decks = json.loads((directory / "decks.json").read_text(encoding="utf-8"))
        event_path = ROOT / "data" / definition.format / "melee/events" / f"{args.event_id}.json"
        if not (event_path.parent.parent / "final_standings" / event_path.name).is_file():
            raise ValueError("Fetch official final standings before materializing ranks")
        apply_final_standings(decks, event_path, ROOT)
        payload = statistics_document_bytes(decks)
        meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
        meta["outputs"]["decks"] = _descriptor("decks", decks, payload)
        (directory / "decks.json").write_bytes(payload)
        (directory / "meta.json").write_bytes(statistics_document_bytes(meta))
        print(json.dumps({"event_id": args.event_id, "state": "materialized"}))
    else:
        print(json.dumps(refresh(ROOT, args.event_id, reviewed_semifinals=args.reviewed_semifinals,
                                 owner_final_440878=args.owner_final_440878)))
