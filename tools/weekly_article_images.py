"""Private article tables for the MTGO part of a delivered weekly data plan."""
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / ".agents/skills/mtgo-weekly-article-images/scripts/generate_images.py"


def read(path):
    return json.loads(path.read_bytes())


def formats_for(plan, registry):
    formats = plan.get("mtgo_formats", [])
    allowed = {f.id for f in registry.formats if f.public and f.state == "executable"
               and "weekly_top8" in f.mtgo.capabilities}
    if (not isinstance(formats, list) or not formats or any(f not in allowed for f in formats)
            or len(set(formats)) != len(formats)):
        raise ValueError("Expected distinct public MTGO weekly Top 8 formats in the data plan")
    return formats


def weekly_sources(root, fmt, monday):
    """Require the same admitted events as the five delivered weekly tables."""
    from mtgmeta.mtgo.publication import resolve_scope

    scope = resolve_scope(root, fmt)
    if scope.week != monday:
        raise ValueError(f"{fmt}: the data plan and admission week differ")
    manifest = {item["event_id"]: item for item in scope.source_manifest}
    sources = {}
    stats = root / "stats" / fmt / "mtgo"
    for offset in range(5):
        start = monday - timedelta(weeks=offset)
        week = start.strftime("%G-W%V")
        table = read(stats / "top8" / f"{week}.json")
        period = {"start": start.isoformat(), "end": (start + timedelta(days=6)).isoformat()}
        if (table["format"] != fmt or table["source"] != "mtgo"
                or table["week"] != period or not table["events"]):
            raise ValueError(f"{fmt}/{week}: missing or mismatched weekly table")
        for event in table["events"]:
            item = manifest[event["event_id"]]
            path = item["source_file"]
            if path in sources or not period["start"] <= event["date"] <= period["end"]:
                raise ValueError(f"{fmt}/{week}: duplicate or misplaced event {path}")
            sources[path] = item["sha256"]
        if offset == 0:
            current = table
    return current, read(stats / "range_1w.json"), sources


def verify_tables(data, current, stats, sources):
    fmt = current["format"]
    files = {p: digest for p, digest in data["input_sha256"].items() if p.startswith("data/")}
    if files != sources:
        raise ValueError(f"{fmt}: five-week inputs differ from the admitted event files")
    period = [current["week"]["start"], current["week"]["end"]]
    if (stats["source"] != "mtgo" or stats["format"] != fmt or data["format"] != fmt
            or data["group_by"] != "parent" or data["draft_note"]
            or stats["classifier_digest"] != current["classifier_digest"]
            or data["classifier_digest"] != current["classifier_digest"]
            or data["current_period"] != period
            or [stats["period"]["start"], stats["period"]["end"]] != period
            or data["totals"][0] != [stats["total_high_score"], stats["total_top8"]]):
        raise ValueError(f"{fmt}: article tables and delivered weekly statistics differ")
    expected = {}
    for event in current["events"]:
        expected[event["event_id"]] = [
            (p["rank"], [p["identity"]["parent_id"], None] if p["identity"] else None)
            for p in event["placements"]]
    actual = {event["event_id"]: [(p["rank"], p["identity"]) for p in event["placements"]]
              for event in data["events"]}
    if (actual != expected or len(data["events"]) != len(expected)
            or any([r for r, _ in entries] != list(range(1, 9)) for entries in actual.values())):
        raise ValueError(f"{fmt}: Top 8 ranks or parents differ from the delivered table")


def changed_images(previous, week, images):
    """Compare only like-for-like batches, verifying the actual earlier PNGs."""
    if previous is None:
        return []
    record = read(previous / "verification.json")
    if record["week"] != week or set(record["images"]) != set(images):
        raise ValueError("Expected previous article images for the same week and formats")
    for name in images:
        if sha256((previous / name).read_bytes()).hexdigest() != record["images"][name]:
            raise ValueError(f"Previous PNG changed: {name}")
    return [name for name, digest in images.items() if record["images"][name] != digest]


def package(archive, output, images):
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as bundle:
        for name in images:
            bundle.write(output / name, arcname=name)
    with ZipFile(archive) as bundle:
        if (bundle.namelist() != list(images)
                or any(sha256(bundle.read(name)).hexdigest() != digest for name, digest in images.items())):
            raise ValueError("Article ZIP does not match the checked PNGs")


def prepare_images(root, plan, output, previous=None):
    from mtgmeta.config import load_format_registry
    from mtgmeta.mtgo.publication import require_private_output, week_monday

    root, output = root.resolve(), output.resolve()
    for repo in (ROOT, root):
        require_private_output(repo, output)
        if any(output.is_relative_to(repo / folder) for folder in ("stats", "data")):
            raise ValueError("Use a private article output directory")
    week = plan["week"]
    monday = week_monday(week)
    formats = formats_for(plan, load_format_registry(root / "configs/formats.yaml"))
    # The classifier reads colour policy and card facts relative to its own module.
    # Use the delivered project checkout, never the ambient installation.
    if not (root / "src/mtgmeta/classifier.py").is_file():
        raise ValueError("Expected the delivered project source together with the statistics")
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Use the article image Python environment with Pillow installed") from exc
    output.mkdir(parents=True, exist_ok=False)
    images = {}
    counts = {}
    for fmt in formats:
        current, stats, sources = weekly_sources(root, fmt, monday)
        count = len(current["events"])
        # Keep 8–14 events balanced across two groups on the same image.
        block = (count + 1) // 2 if 7 < count <= 14 else 7
        folder = output / fmt
        subprocess.run([sys.executable, "-X", "utf8", str(RENDERER), "--repo", str(root),
                        "--code-root", str(root), "--format", fmt, "--week", week,
                        "--out", str(folder), "--expected-current-events", str(count),
                        "--events-per-block", str(block)], check=True, stdout=subprocess.DEVNULL)
        verify_tables(read(folder / "table-data.json"), current, stats, sources)
        counts[fmt] = count
        for kind in ("top8", "shares"):
            path = folder / f"{fmt}-{week}-{kind}.png"
            with Image.open(path, formats=["PNG"]) as image:
                image.load()
            images[path.relative_to(output).as_posix()] = sha256(path.read_bytes()).hexdigest()

    archive = output / f"MTGO-{week}-parent-article-images.zip"
    changed = changed_images(previous, week, images)
    package(archive, output, images)
    result = {"week": week, "events": counts, "images": images, "archive": str(archive),
              "changed": changed}
    if changed:
        delta = output / f"MTGO-{week}-replacements.zip"
        package(delta, output, {name: images[name] for name in changed})
        result["replacements"] = str(delta)
    (output / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
