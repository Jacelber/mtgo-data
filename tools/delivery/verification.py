"""Check fixed materials using existing product contracts; never invent consent.

These local checks are not an independently protected permission boundary.
"""
from __future__ import annotations

import json
from pathlib import Path

from tools.delivery import packages
from mtgmeta.generation_progress import files


def _read_inputs(record):
    identity = record["identity"]
    site = Path(record["progress"].get("site") or identity["site"])
    return {
        "material": material_snapshot(Path(identity["root"]), identity["scope"]),
        "site": {p.relative_to(site).as_posix(): packages.sha256(p)
                 for p in site.rglob("*") if p.is_file()},
        "references": {r["path"]: packages.sha256(Path(r["path"])) for r in identity["references"]},
    }


def verification_basis(record, candidate, capture=None):
    """Cheap byte identity, not another product validation or an authority token."""
    import sys
    from importlib.metadata import version
    from mtgmeta.resource_progress import digest
    executing = Path(__file__).resolve().parents[2]
    implementation = files(executing, [
        'tools/delivery/*.py', 'build_pages_artifact.py', 'tools/build_*.py',
        'src/mtgmeta/**/*.py', 'src/mtgmeta/data/*.json', 'schemas/*.json', 'requirements*.txt'])
    observed = _read_inputs(record)
    if capture is not None:
        capture.update(observed)
    return digest({'identity': record['identity'], **observed, 'manifest': packages.sha256(candidate / 'manifest.json'),
        'package': packages.sha256(candidate / 'product.tar.gz'), 'implementation': implementation,
        'environment': {'python': sys.version, 'platform': sys.platform,
                        'dependencies': {name: version(name) for name in ('jsonschema', 'PyYAML')}}})


def verify_once(record, candidate, save_record, *, verifier=None):
    """Reuse only a completed check of the same bytes, inputs and implementation."""
    observed = {}
    basis = verification_basis(record, candidate, observed)
    if record['progress'].get('verification') == {'passed': True, 'basis': basis}:
        return 'reused'
    # Remove stale success before starting; a failed check never becomes reusable.
    record['progress'].pop('verification', None)
    if verifier is None:
        _verify_observed(record, candidate, observed)
    else:
        verifier(record, candidate)
    if verification_basis(record, candidate) != basis:
        raise ValueError('Candidate or verification inputs changed during validation')
    record['progress']['verification'] = {'passed': True, 'basis': basis}
    save_record()
    return 'executed'


def material_snapshot(root, scope):
    from build_pages_artifact import load_config, publication_paths, publication_input_snapshot
    from mtgmeta.classifier_closure import _protected_input_fingerprints
    root = Path(root)
    config_path = root / "configs/pages_publication.json"
    if not config_path.is_file():
        return None  # Synthetic adapter tests; the real verifier rejects this.
    config = load_config(root, config_path)
    hashes, protected = publication_input_snapshot(root, publication_paths(root, config))
    formats = set(scope.get("mtgo_formats", [])) | {item["format"] for item in scope.get("melee", [])}
    # A requested format need not be among the currently public products.
    inputs = {fmt: protected[fmt] if fmt in protected else _protected_input_fingerprints(root, fmt)
              for fmt in sorted(formats)}
    return {"files": hashes, "inputs": inputs}


def verify_material(record, candidate):
    """Standalone checks always read fresh inputs, even for a previously verified record."""
    _verify_observed(record, candidate, _read_inputs(record))


def _verify_observed(record, candidate, observed):
    from build_pages_artifact import load_config, publication_paths, validate_publication
    from mtgmeta.mtgo.publication import resolve_scope
    identity = record["identity"]
    root = Path(identity["root"])
    fixed = identity.get("material")
    if fixed is None or observed["material"] != fixed:
        raise ValueError("Fixed material changed or missing; compare with the confirmed standard before repair")
    for ref in identity["references"]:
        if observed["references"][ref["path"]] != ref["sha256"]:
            raise ValueError("Existing confirmation or scope reference changed")
    manifest = json.loads((candidate / "manifest.json").read_text(encoding="utf-8"))
    actual = {}
    packages.verify(candidate / "product.tar.gz", manifest, target=identity["target"], file_hashes=actual)
    config = load_config(root, root / "configs/pages_publication.json")
    selected = publication_paths(root, config)
    from tools.build_archetype_visuals import require_public_representatives
    require_public_representatives(root, selected)
    weeks = validate_publication(root, config, selected) or {}
    formats = identity["scope"].get("mtgo_formats", [])
    melee = identity["scope"].get("melee", [])
    if (len(formats) != len(set(formats)) or (not formats and not melee)
            or (identity["kind"] == "landing_content" and not formats)):
        raise ValueError("Delivery requires distinct admitted formats")
    for fmt in formats:
        week = weeks.get(fmt) or resolve_scope(root, fmt).week.strftime("%G-W%V")
        if week != identity["scope"]["week"]:
            raise ValueError("Delivery differs from admitted data week")
    for item in melee:
        catalog = json.loads((root / f"stats/{item['format']}/melee/index.json").read_text(encoding="utf-8"))
        if sum(str(entry["event_id"]) == item["event_id"] for entry in catalog["events"]) != 1:
            raise ValueError("Selected Melee event is missing or duplicated")
    # Compare the whole public package to the fixed selected site, not a few probes.
    site = Path(record["progress"].get("site") or identity["site"])
    expected_site = record["progress"].get("site_files") or identity.get("site_files")
    if expected_site is None or observed["site"] != expected_site:
        raise ValueError("Fixed site changed or lacks its completed build record")
    expected = {name: digest for name, digest in expected_site.items()
                if Path(name).name != packages.VERSION_FILE}
    if actual != expected:
        raise ValueError("Package differs from fixed candidate")
    prefixes = [item["public_prefix"] + "/" for item in config["generated_overlays"]]
    extras = [name for name in actual if name not in selected and name != ".nojekyll"
              and not any(name.startswith(prefix) for prefix in prefixes)]
    if extras:
        raise ValueError("Non-public package files: " + ", ".join(extras[:10]))
    if not selected <= set(actual):
        raise ValueError("Package omits selected public files")
    editable = set()
    if identity["kind"] == "landing_content":
        week = identity["scope"]["week"]
        for fmt in formats:
            base = f"stats/{fmt}/mtgo/landing"
            editable.update({f"{base}/current.json", f"{base}/features/{week}.json",
                             f"{base}/features/index.json"})
            editable.update(f"{base}/weeks/{week}/{part}.json" for part in
                            ("range", "completeness", "environment_decks", "feature_decks"))
            index = f"{base}/features/index.json"
            before = json.loads((root / index).read_text(encoding="utf-8"))
            after = json.loads((site / index).read_text(encoding="utf-8"))
            def historical(value):
                return {**value, "weeks": [item for item in value["weeks"] if item["week"] != week]}
            if historical(before) != historical(after):
                raise ValueError("Content delivery changes historical Feature index")
    for relative in selected:
        if relative not in editable and actual[relative] != packages.sha256(root / relative):
            raise ValueError("Package changes an unreviewed product: " + relative)
    # Validate overlays as resources, not arbitrary files sharing a public prefix.
    from tools import build_simple_card_localization as names, build_landing_card_image_cache as images
    for overlay in config["generated_overlays"]:
        bundle = site / overlay["public_prefix"]
        if overlay["id"] == "card_localization":
            names.verify_bundle(root, bundle)
        elif overlay["id"] == "landing_card_images":
            images.verify_cache_bundle(root, bundle)
        else:
            raise ValueError("Unsupported resource overlay")
    if identity["kind"] == "landing_content":
        from mtgmeta.mtgo.review_submission import require_accepted, preview_packet
        accepted = [json.loads(Path(ref["path"]).read_text(encoding="utf-8")) for ref in identity["references"]]
        for fmt in formats:
            matches = [item for item in accepted if item.get("submission", {}).get("format") == fmt
                       and item["submission"].get("kind") == "preview"]
            if len(matches) != 1:
                raise ValueError("Content delivery lacks the existing page acceptance")
            envelope = matches[0]
            if envelope["submission"].get("week") != identity["scope"]["week"]:
                raise ValueError("Content acceptance differs from the selected week")
            require_accepted(envelope["submission"], envelope["decisions"], current=preview_packet(site, fmt))
