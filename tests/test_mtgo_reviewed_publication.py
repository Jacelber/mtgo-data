"""Synthetic publication membership; no current event or week is an oracle."""
from datetime import date
from hashlib import sha256
import json
import os

import pytest

from mtgmeta.mtgo.publication import PublicationError, resolve_timeline


def _baseline():
    return {"week": "2025-W02", "event_ids": ["100"]}


def test_unreviewed_week_blocks_a_later_accepted_week():
    events = {"100": date(2025, 1, 6), "200": date(2025, 1, 13),
              "300": date(2025, 1, 20)}
    end, ids = resolve_timeline(_baseline(), [{"week": "2025-W04", "event_ids": ["300"]}], events)
    assert end == date(2025, 1, 6)
    assert ids == frozenset({"100"})


def test_empty_week_can_be_crossed_but_never_admits_late_event():
    events = {"100": date(2025, 1, 6), "300": date(2025, 1, 20)}
    reviews = [{"week": "2025-W04", "event_ids": ["300"],
                "observed_empty_weeks": ["2025-W03"]}]
    end, ids = resolve_timeline(_baseline(), reviews, events)
    assert end == date(2025, 1, 20)
    assert ids == frozenset({"100", "300"})
    events["200"] = date(2025, 1, 13)
    end, ids = resolve_timeline(_baseline(), reviews, events)
    assert "200" not in ids
    assert end == date(2025, 1, 20)


def test_completed_never_grants_data_admission():
    baseline = {**_baseline(), "completed": True}
    end, ids = resolve_timeline(baseline, [], {"100": date(2025, 1, 6), "200": date(2025, 1, 13)})
    assert end == date(2025, 1, 6)
    assert ids == frozenset({"100"})


def test_formats_advance_independently_without_landing_acceptance():
    events = {"100": date(2025, 1, 6), "200": date(2025, 1, 13)}
    accepted = [{"week": "2025-W03", "event_ids": ["200"]}]
    assert resolve_timeline(_baseline(), accepted, events) == (
        date(2025, 1, 13), frozenset({"100", "200"}))
    assert resolve_timeline(_baseline(), [], events) == (
        date(2025, 1, 6), frozenset({"100"}))


def test_late_event_in_accepted_week_is_not_implicitly_admitted():
    events = {"100": date(2025, 1, 6), "101": date(2025, 1, 7),
              "200": date(2025, 1, 13), "201": date(2025, 1, 14)}
    end, ids = resolve_timeline(_baseline(), [{"week": "2025-W03", "event_ids": ["200"]}], events)
    assert end == date(2025, 1, 13)
    assert ids == frozenset({"100", "200"})


@pytest.mark.parametrize("reviews", [
    [{"week": "2025-W03", "event_ids": ["999"]}],
    [{"week": "2025-W04", "event_ids": ["200"]}],
    [{"week": "2025-W03", "event_ids": ["200", "200"]}],
])
def test_invalid_admission_fails_closed(reviews):
    with pytest.raises(PublicationError):
        resolve_timeline(_baseline(), reviews, {"100": date(2025, 1, 6), "200": date(2025, 1, 13)})


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_real_internal_failure_resumes_completed_statistics(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import subprocess
    from mtgmeta import classifier_closure, catalog
    from mtgmeta.mtgo import publication, stats, matchup, completeness, metadata, landing_editorial
    registry = _repository(tmp_path)
    colors = tmp_path / "configs/archetype_mana_identities.yaml"
    identities = json.loads(colors.read_text())
    identities["formats"]["modern"]["approved"] = {"alpha/child": ["u"]}
    _write(colors, identities)
    _generate(tmp_path, "standard")
    # Eight different players have the same list. Statistics and matchups
    # should compute it once; resumed Top 8 and reports start a fresh cache.
    from mtgmeta import classifier
    original_classify = classifier.classify_counts
    computations = []

    def count_classifications(rules, main, side):
        computations.append(rules.format)
        return original_classify(rules, main, side)

    monkeypatch.setattr(classifier, "classify_counts", count_classifications)
    calls = {"stats": 0, "matchup": 0, "completeness": 0}
    real_stats, real_matchup = stats.build_all_stats, matchup.build_all_matchups
    real_completeness = completeness.build_all_completeness
    def counted(name, function):
        def run(*args, **kwargs):
            calls[name] += 1
            if name == "completeness" and calls[name] == 1:
                raise OSError("third real producer interrupted")
            return function(*args, **kwargs)
        return run
    monkeypatch.setattr(stats, "build_all_stats", counted("stats", real_stats))
    monkeypatch.setattr(matchup, "build_all_matchups", counted("matchup", real_matchup))
    monkeypatch.setattr(completeness, "build_all_completeness", counted("completeness", real_completeness))
    # This fixture has no Git or platform. Production generation and publication
    # binding checks are real; unrelated registry/platform adapters are isolated.
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=b"", returncode=0))
    monkeypatch.setattr(metadata, "rules_last_commit_iso", lambda *a: "2025-02-03T00:00:00Z")
    def check_catalog(stage):
        from mtgmeta.mana_identity import rendered_mana_identities
        assert rendered_mana_identities(stage, "standard")["alpha"] == ("r",)
        assert (stage / "assets/js/phase8/archetype-visuals.js").read_text().startswith(
            "// Preserve the existing representative bindings.\n")
    monkeypatch.setattr(catalog, "write_catalog", check_catalog)
    monkeypatch.setattr(landing_editorial, "generate_public_name_contract", lambda *a: None)
    monkeypatch.setattr(classifier_closure, "inspect_format", lambda *a: {"state": "CURRENT"})
    # An unregistered parent in the last format must block the first producer.
    with pytest.raises(ValueError, match="modern.*missing mana identities: alpha"):
        publication.stage_publications(tmp_path, ["standard", "modern"])
    assert calls["stats"] == 0
    with pytest.raises(OSError, match="third real"):
        publication.stage_publications(tmp_path, ["standard"])
    assert computations == ["standard"]
    locator = tmp_path.parent / (tmp_path.name + ".publication-standard.json")
    stage = __import__("pathlib").Path(json.loads(locator.read_text())["stage"])
    original = (stage / "stats/standard/mtgo/index.json").read_bytes()
    # Repairing only Modern's colors and admission must preserve Standard.
    identities["formats"]["modern"]["approved"]["alpha"] = ["u"]
    _write(colors, identities)
    registry["data_admissions"]["formats"]["modern"]["initial"]["evidence"] = "updated"
    _write(tmp_path / publication.ADMISSION_PATH, registry)
    result = publication.stage_publications(tmp_path, ["standard"])
    assert result["stage"] == str(stage)
    assert computations == ["standard", "standard"]
    assert "mana-identities" in result["executed_steps"]
    assert calls == {"stats": 1, "matchup": 1, "completeness": 2}
    assert (stage / "stats/standard/mtgo/index.json").read_bytes() == original
    assert publication.inspect_publication(stage, "standard") == []
    # Unrelated renderer change keeps those exact generated products.
    renderer = tmp_path / "src/mtgmeta/mtgo/landing.py"
    renderer.parent.mkdir(parents=True, exist_ok=True)
    renderer.write_text("# unrelated renderer change\n")
    publication.stage_publications(tmp_path, ["standard"])
    assert calls == {"stats": 1, "matchup": 1, "completeness": 2}
    # Git metadata affects only hierarchy/metadata, even if rule bytes match.
    monkeypatch.setattr(metadata, "rules_last_commit_iso", lambda *a: "2025-02-04T00:00:00Z")
    dated = publication.stage_publications(tmp_path, ["standard"])
    assert "standard/hierarchy" in dated["executed_steps"]
    assert "standard/metadata" in dated["executed_steps"]
    assert calls == {"stats": 1, "matchup": 1, "completeness": 2}
    assert json.loads((stage / "stats/standard/mtgo/meta.json").read_text())["rules_updated"] == "2025-02-04T00:00:00Z"
    # A shared input/classification dependency invalidates affected producers.
    (tmp_path / "src/mtgmeta/classifier.py").write_text("# changed classification implementation\n")
    publication.stage_publications(tmp_path, ["standard"])
    assert calls == {"stats": 2, "matchup": 2, "completeness": 3}


def _repository(root):
    from mtgmeta.mtgo.publication import _digest
    formats, admissions, names = [], {}, []
    for fmt in ("standard", "modern"):
        formats.append({"id": fmt, "display_name": fmt.title(), "state": "executable", "public": True,
            "mtgo": {"enabled": True, "event_collection_enabled": True,
                "capabilities": ["classification", "event_statistics", "range_statistics", "matchup_statistics",
                                 "weekly_top8", "completeness_reporting", "metadata_generation", "catalog_generation"],
                "paths": {"events": f"data/{fmt}", "matches": f"data/{fmt}/mtgo/matches",
                          "rules": f"my_archetypes/{fmt}.yaml", "statistics": f"stats/{fmt}/mtgo",
                          "reports": f"reports/{fmt}/mtgo"}}})
        for event_id, day in (("100", "2025-01-06"), ("200", "2025-01-13"), ("300", "2025-01-20")):
            _write(root / f"data/{fmt}/{event_id}.json", {
                "event_id": event_id, "format": f"C{fmt.upper()}", "description": "Synthetic Challenge",
                "starttime": day + "T12:00:00Z", "player_count": 8,
                "players": [{"player": f"Player {rank}", "loginid": str(rank), "final_rank": rank,
                             "swiss_score": 9, "main_deck": [{"name": "Signal Card", "qty": 60}],
                             "sideboard": [{"name": "Side Card", "qty": 15}]} for rank in range(1, 9)]})
        _write(root / f"my_archetypes/{fmt}.yaml", {"schema_version": "1.0.0", "format": fmt,
            "archetypes": [{"id": "alpha", "name": "Alpha", "priority": 100,
                "rules": [{"id": "alpha-rule", "priority": 100,
                           "conditions": {"all": [{"card": "Signal Card", "zone": "main"}]}}]}]})
        source = f"data/{fmt}/100.json"
        admissions[fmt] = {"initial": {"kind": "grandfathered_existing_public_scope", **_baseline(),
            "source_manifest_digest": _digest([{"event_id": "100", "source_file": source,
                                                "sha256": sha256((root / source).read_bytes()).hexdigest()}]),
            "evidence": "synthetic grandfathered scope, not full human review"}, "weekly_acceptances": []}
        names.append({"format": fmt, "parent_id": "alpha", "subtype_id": None, "english": "Alpha",
                      "chinese": "甲类", "review_status": "approved"})
        _write(root / f"stats/{fmt}/mtgo/landing/current.json", {"week": {"id": "2025-W02"}, "source_event_ids": ["100"]})
        _write(root / f"stats/{fmt}/archetype_names.json", {})
    _write(root / "configs/formats.yaml", {"schema_version": "1.3.0", "formats": formats})
    _write(root / "configs/archetype_mana_identities.yaml", {
        "schema_version": "1.0", "formats": {
            "standard": {"approved": {"alpha": ["r"]}},
            "modern": {"approved": {"alpha": ["u"]}},
        }})
    visuals = root / "assets/js/phase8/archetype-visuals.js"
    visuals.parent.mkdir(parents=True, exist_ok=True)
    visuals.write_text("// Preserve the existing representative bindings.\nconst manaIdentities = Object.freeze({\n});\n")
    _write(root / "configs/mtgo_archetype_names.yaml", {"schema_version": "1.0.0", "names": names})
    _write(root / "configs/mtgo_intentional_unknowns.yaml", {"schema_version": "1.0.0", "records": []})
    _write(root / "stats/catalog.json", {})
    registry = {"schema_version": "1.2.0", "records": [],
                "data_admissions": {"schema_version": "1.0.0", "formats": admissions}}
    _write(root / "configs/mtgo_weekly_review_completions.yaml", registry)
    return registry


def _generate(root, fmt):
    from mtgmeta.mtgo import stats, matchup, top8, completeness, metadata
    from mtgmeta.classification_reports_cli import generate_reports
    fixed = {"today": date(2025, 2, 3), "generated_at": "2025-02-03T00:00:00Z"}
    stats.build_all_stats(root, fmt, **fixed)
    matchup.build_all_matchups(root, fmt, **fixed)
    top8.build_all_top8(root, fmt, **fixed)
    completeness.build_all_completeness(root, fmt, **fixed)
    metadata.generate_hierarchy_catalog(root, fmt, rules_updated=fixed["generated_at"])
    generate_reports(root, fmt)
    metadata.generate_metadata(root, fmt, data_updated=fixed["generated_at"], rules_updated=fixed["generated_at"])


def test_all_public_producers_share_membership_and_standard_can_publish_before_landing(tmp_path, monkeypatch):
    from mtgmeta.mtgo import publication
    from mtgmeta.mtgo.publication import acceptance_record, inspect_publication, resolve_scope
    from mtgmeta.weekly_review import build_mtgo_weekly_review
    registry = _repository(tmp_path)
    for fmt in ("standard", "modern"):
        _generate(tmp_path, fmt)
        assert inspect_publication(tmp_path, fmt) == []
        index = json.loads((tmp_path / f"reports/{fmt}/mtgo/index.json").read_text())
        assert index["event_count"] == 1
        assert index["summary"]["total_decks"] == 8
    modern_before = {path.relative_to(tmp_path): path.read_bytes()
                     for directory in ("stats/modern", "reports/modern")
                     for path in (tmp_path / directory).rglob("*.json")}
    landing = tmp_path / "stats/standard/mtgo/landing/current.json"
    old_landing = landing.read_bytes()
    review = build_mtgo_weekly_review(tmp_path, "standard", "2025-W03")
    assert review["event_ids"] == ["200"]  # private review is not the public Top 8 window
    unknown_scopes = []
    read_unknowns = publication.intentional_unknowns
    monkeypatch.setattr(publication, "intentional_unknowns", lambda root, formats=None:
                        unknown_scopes.append(formats) or read_unknowns(root, formats))
    row = acceptance_record(tmp_path, "standard", "2025-W03",
        expected_review_digest=review["classification_review_digest"], accepted_on="2025-02-03", evidence="synthetic Owner acceptance")
    assert unknown_scopes == [("standard",)]
    registry["data_admissions"]["formats"]["standard"]["weekly_acceptances"].append(row)
    _write(tmp_path / "configs/mtgo_weekly_review_completions.yaml", registry)
    _generate(tmp_path, "standard")
    assert inspect_publication(tmp_path, "standard") == []
    assert resolve_scope(tmp_path, "standard").event_ids == {"100", "200"}
    assert resolve_scope(tmp_path, "modern").event_ids == {"100"}
    assert all((tmp_path / path).read_bytes() == content for path, content in modern_before.items())
    assert landing.read_bytes() == old_landing
    assert registry["records"] == []
    assert "300" in resolve_scope(tmp_path, "standard").pending_event_ids


def test_publication_scope_is_local_to_one_inspection(tmp_path, monkeypatch):
    from mtgmeta.mtgo import publication

    _repository(tmp_path)
    _generate(tmp_path, "standard")
    original = publication.resolve_scope
    reads = []

    def counted(root, fmt):
        reads.append(fmt)
        return original(root, fmt)

    monkeypatch.setattr(publication, "resolve_scope", counted)
    assert publication.inspect_publication(tmp_path, "standard") == []
    assert reads == ["standard"]
    source = tmp_path / "data/standard/100.json"
    data = source.read_bytes()
    changed = data.replace(b"Signal Card", b"Second Card")
    assert changed != data and len(changed) == len(data)
    source.write_bytes(changed)
    with pytest.raises(PublicationError, match="binding has changed"):
        publication.inspect_publication(tmp_path, "standard")
    assert reads == ["standard", "standard"]


def test_current_binding_rejects_unadmitted_references_even_if_rehashed(tmp_path):
    from mtgmeta.mtgo.publication import inspect_publication, publication_binding
    _repository(tmp_path)
    _generate(tmp_path, "standard")
    _write(tmp_path / "reports/standard/mtgo/leak.json", {"records": [{"event_id": "200"}]})
    path = tmp_path / "stats/standard/mtgo/meta.json"
    meta = json.loads(path.read_text())
    meta["publication"] = publication_binding(tmp_path, "standard")
    _write(path, meta)
    assert any("unadmitted public event" in issue for issue in inspect_publication(tmp_path, "standard"))
    assert any("public report population" in issue for issue in inspect_publication(tmp_path, "standard"))


def test_nested_tabletop_references_keep_source_membership_separate():
    from mtgmeta.mtgo.publication import referenced_event_ids
    document = {"source": "mtgo", "source_event_ids": ["100"], "features": [
        {"deck": {"source": "melee", "event_id": "411350"}},
        {"deck": {"event_id": "200"}},
        {"source": "melee", "event_ids": ["459699"],
         "nested": {"source": "mtgo", "event_id": "300"}},
    ], "counts": {"source": {"event_id": "400"}}}
    assert referenced_event_ids(document) == {"100", "200", "300", "400"}
    assert referenced_event_ids(document, source="melee") == {"411350", "459699"}


def test_public_landing_accepts_only_admitted_same_format_melee_references(tmp_path):
    import shutil
    from pathlib import Path
    from mtgmeta.mtgo.publication import inspect_publication, publication_binding
    _repository(tmp_path)
    _generate(tmp_path, "modern")
    shutil.copyfile(Path(__file__).resolve().parents[1] / "configs/melee_events.yaml",
                    tmp_path / "configs/melee_events.yaml")
    _write(tmp_path / "stats/modern/melee/index.json", {"events": [{"event_id": "411350"}]})
    artifact = tmp_path / "stats/modern/mtgo/landing/features/source-check.json"
    _write(artifact, {"source": "mtgo", "source_event_ids": ["100"],
                      "deck": {"source": "melee", "event_id": "411350"}})
    meta_path = tmp_path / "stats/modern/mtgo/meta.json"
    meta = json.loads(meta_path.read_text())
    meta["publication"] = publication_binding(tmp_path, "modern")
    _write(meta_path, meta)
    assert inspect_publication(tmp_path, "modern") == []
    _write(artifact, {"source": "mtgo", "deck": {"source": "melee", "event_id": "999999"}})
    meta["publication"] = publication_binding(tmp_path, "modern")
    _write(meta_path, meta)
    assert any("unadmitted public Melee event" in item for item in inspect_publication(tmp_path, "modern"))
    _write(artifact, {"source": "mtgo", "deck": {"event_id": "200"}})
    meta["publication"] = publication_binding(tmp_path, "modern")
    _write(meta_path, meta)
    assert any("unadmitted public event" in item for item in inspect_publication(tmp_path, "modern"))


def test_changed_accepted_source_and_public_review_destination_fail_closed(tmp_path):
    from mtgmeta.mtgo.publication import require_private_output, resolve_scope
    _repository(tmp_path)
    _write(tmp_path / "configs/pages_publication.json", {
        "site_files": [], "site_directories": ["stats", "reports"],
        "excluded_patterns": ["stats/*/mtgo/landing/review/*"]})
    with pytest.raises(PublicationError, match="Pages"):
        require_private_output(tmp_path, tmp_path / "reports/pending.json")
    require_private_output(tmp_path, tmp_path / "stats/standard/mtgo/landing/review/private.json")
    require_private_output(tmp_path, tmp_path / "task-local/review.json")
    source = tmp_path / "data/standard/100.json"
    source.write_text(source.read_text() + "\n")
    with pytest.raises(PublicationError, match="source binding"):
        resolve_scope(tmp_path, "standard")


def test_first_public_format_uses_reviewed_initial_scope_without_false_history(tmp_path):
    from mtgmeta.mtgo.publication import resolve_scope

    registry = _repository(tmp_path)
    initial = registry["data_admissions"]["formats"]["standard"]["initial"]
    initial.update(
        kind="owner_accepted_initial_public_scope",
        accepted_classifier_subject="a" * 64,
        classification_review_digest="b" * 64,
        accepted_on="2025-01-13",
        evidence="synthetic Owner acceptance of the complete private product",
    )
    _write(tmp_path / "configs/mtgo_weekly_review_completions.yaml", registry)
    scope = resolve_scope(tmp_path, "standard")
    assert scope.event_ids == frozenset({"100"})
    assert scope.week == date(2025, 1, 6)


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("accepted_classifier_subject", "not-a-digest", "accepted_classifier_subject"),
        ("classification_review_digest", None, "classification_review_digest"),
        ("accepted_on", "2025-01-12", "precedes the complete natural week"),
    ],
)
def test_reviewed_initial_scope_fails_closed_on_invalid_acceptance(
    tmp_path, field, value, message
):
    from mtgmeta.mtgo.publication import resolve_scope

    registry = _repository(tmp_path)
    initial = registry["data_admissions"]["formats"]["standard"]["initial"]
    initial.update(
        kind="owner_accepted_initial_public_scope",
        accepted_classifier_subject="a" * 64,
        classification_review_digest="b" * 64,
        accepted_on="2025-01-13",
    )
    initial[field] = value
    _write(tmp_path / "configs/mtgo_weekly_review_completions.yaml", registry)
    with pytest.raises(PublicationError, match=message):
        resolve_scope(tmp_path, "standard")


def test_staging_failure_never_materializes_partial_format(tmp_path, monkeypatch):
    from mtgmeta.mtgo import publication, stats
    from mtgmeta import classifier_closure
    import subprocess
    _repository(tmp_path)
    _generate(tmp_path, "standard")
    before = {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    monkeypatch.setattr(classifier_closure, "_protected_input_fingerprints", lambda *args: {})
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)
    def fail(stage, fmt):
        assert stage != tmp_path
        _write(stage / f"stats/{fmt}/mtgo/partial.json", {"partial": True})
        raise OSError("synthetic generator failure")
    monkeypatch.setattr(stats, "build_all_stats", fail)
    with pytest.raises(OSError, match="generator failure"):
        publication.stage_publication(tmp_path, "standard", execute=True)
    assert {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()} == before


def test_unknown_policy_is_not_expanded_by_data_acceptance(tmp_path):
    from mtgmeta.mtgo.publication import acceptance_record
    from mtgmeta.weekly_review import build_mtgo_weekly_review
    _repository(tmp_path)
    path = tmp_path / "data/standard/200.json"
    event = json.loads(path.read_text())
    event["players"][0]["main_deck"] = [{"name": "Unresolved Card", "qty": 60}]
    _write(path, event)
    review = build_mtgo_weekly_review(tmp_path, "standard", "2025-W03")
    with pytest.raises(PublicationError, match="Unknown policy"):
        acceptance_record(tmp_path, "standard", "2025-W03",
            expected_review_digest=review["classification_review_digest"],
            accepted_on="2025-02-03", evidence="synthetic acceptance cannot override Unknown policy")


def test_execute_materializes_only_after_existing_deterministic_validation(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import subprocess
    from mtgmeta import classifier_closure, catalog
    from mtgmeta.mtgo import publication, metadata, landing_editorial
    _repository(tmp_path)
    _generate(tmp_path, "standard")
    before = {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    calls = []
    environments = []
    def run(command, **kwargs):
        calls.append([str(part) for part in command])
        environments.append(kwargs.get("env"))
        return SimpleNamespace(stdout=b"", returncode=0)
    monkeypatch.setenv("PYTHONPATH", "sentinel-dependencies")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(metadata, "rules_last_commit_iso", lambda *args: "2025-02-03T00:00:00Z")
    monkeypatch.setattr(catalog, "write_catalog", lambda *args: None)
    monkeypatch.setattr(landing_editorial, "generate_public_name_contract", lambda *args: None)
    def mtgo_current_with_stale_melee(*_args):
        names = (
            "mtgo_statistics", "mtgo_matchups", "mtgo_top8", "mtgo_hierarchy",
            "mtgo_landing", "public_archetype_names", "classification_reports",
            "mtgo_publication",
        )
        return {
            "state": "STALE_REGENERABLE",
            "families": {
                **{name: {"state": "CURRENT"} for name in names},
                "melee": {"state": "STALE_REGENERABLE"},
            },
        }

    monkeypatch.setattr(classifier_closure, "inspect_format", mtgo_current_with_stale_melee)
    materialize = classifier_closure._materialize_with_rollback
    def replace(root, stage, paths, **kwargs):
        assert {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()} == before
        executed = "\n".join(" ".join(command) for command in calls)
        for name in ("validate_schemas.py", "validate_output_invariants.py"):
            assert name in executed
        assert "--format standard" in executed
        assert "--format modern" not in executed
        assert not any("--full" in command or "pytest" in command for command in calls)
        assert "playwright" not in executed
        assert "production-pages.spec.js" not in executed
        validator_index = next(
            index
            for index, command in enumerate(calls)
            if any("validate_schemas.py" in part for part in command)
        )
        assert environments[validator_index]["PYTHONPATH"].split(os.pathsep)[-1] == (
            "sentinel-dependencies"
        )
        assert all(path.startswith(("stats/standard/", "reports/standard/")) or path == "stats/catalog.json" for path in paths)
        materialize(root, stage, paths, **kwargs)
    monkeypatch.setattr(classifier_closure, "_materialize_with_rollback", replace)
    result = publication.stage_publication(tmp_path, "standard", execute=True)
    assert result["executed"] is True
    assert result["publication_node"] == "reviewed_data"
    assert publication.inspect_publication(tmp_path, "standard") == []
    for path, content in before.items():
        if str(path).replace("\\", "/").startswith(("data/", "configs/", "stats/modern/")):
            assert (tmp_path / path).read_bytes() == content


@pytest.mark.parametrize("mutation", ["same_stat_edit", "added", "deleted"])
def test_read_only_validator_cannot_change_candidate_bytes(tmp_path, monkeypatch, mutation):
    from pathlib import Path
    from types import SimpleNamespace
    import subprocess
    from mtgmeta import classifier_closure, catalog
    from mtgmeta.mtgo import publication, metadata, landing_editorial
    _repository(tmp_path)
    _generate(tmp_path, "standard")
    original = (tmp_path / "data/standard/100.json").read_bytes()
    def run(command, **kwargs):
        if any(str(item).endswith("validate_schemas.py") for item in command):
            target = Path(kwargs["cwd"]) / "data/standard/100.json"
            if mutation == "same_stat_edit":
                stat = target.stat()
                target.write_bytes(b"X" + target.read_bytes()[1:])
                os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            elif mutation == "deleted":
                target.unlink()
            else:
                target.with_name("unexpected.json").write_text("{}")
        return SimpleNamespace(stdout=b"", returncode=0)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(metadata, "rules_last_commit_iso", lambda *a: "2025-02-03T00:00:00Z")
    monkeypatch.setattr(catalog, "write_catalog", lambda *a: None)
    monkeypatch.setattr(landing_editorial, "generate_public_name_contract", lambda *a: None)
    monkeypatch.setattr(classifier_closure, "inspect_format", lambda *a: {"state": "CURRENT"})
    with pytest.raises(publication.PublicationError, match="Read-only validation changed"):
        publication.stage_publications(tmp_path, ["standard"], execute=True)
    assert (tmp_path / "data/standard/100.json").read_bytes() == original


def test_staged_mtgo_closure_does_not_hide_stale_mtgo_data() -> None:
    from mtgmeta.mtgo.publication import _staged_mtgo_closure_issues

    families = {
        name: {"state": "CURRENT"}
        for name in (
            "mtgo_statistics", "mtgo_matchups", "mtgo_top8", "mtgo_hierarchy",
            "mtgo_landing", "public_archetype_names", "classification_reports",
            "mtgo_publication",
        )
    }
    families["melee"] = {"state": "STALE_REGENERABLE"}
    assert _staged_mtgo_closure_issues({"state": "STALE_REGENERABLE", "families": families}) == {}

    families["mtgo_statistics"] = {"state": "STALE_REGENERABLE"}
    assert _staged_mtgo_closure_issues({"state": "STALE_REGENERABLE", "families": families}) == {
        "mtgo_statistics": "STALE_REGENERABLE"
    }


def test_joint_staging_converges_two_stale_public_formats(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import subprocess
    from mtgmeta import classifier_closure, catalog
    from mtgmeta.mtgo import publication, metadata, landing_editorial

    _repository(tmp_path)
    for fmt in ("standard", "modern"):
        _generate(tmp_path, fmt)
        landing = tmp_path / f"stats/{fmt}/mtgo/landing/current.json"
        document = json.loads(landing.read_text())
        document["accepted_revision"] = "joint-staging"
        _write(landing, document)
        assert publication.inspect_publication(tmp_path, fmt)

    calls = []

    def run(command, **kwargs):
        calls.append([str(part) for part in command])
        return SimpleNamespace(stdout=b"", returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(
        classifier_closure, "_protected_input_fingerprints", lambda *args: {}
    )
    monkeypatch.setattr(
        metadata, "rules_last_commit_iso", lambda *args: "2025-02-03T00:00:00Z"
    )
    monkeypatch.setattr(catalog, "write_catalog", lambda *args: None)
    monkeypatch.setattr(
        landing_editorial, "generate_public_name_contract", lambda *args: None
    )
    monkeypatch.setattr(
        classifier_closure, "inspect_format", lambda *args: {"state": "CURRENT"}
    )

    result = publication.stage_publications(
        tmp_path, ("standard", "modern"), execute=True
    )

    assert result["formats"] == ["standard", "modern"]
    assert any(path.startswith("stats/standard/") for path in result["changed_paths"])
    assert any(path.startswith("stats/modern/") for path in result["changed_paths"])
    assert publication.inspect_publication(tmp_path, "standard") == []
    assert publication.inspect_publication(tmp_path, "modern") == []
    commands = [" ".join(command) for command in calls]
    invariant_commands = [command for command in commands if "validate_output_invariants.py" in command]
    assert len(invariant_commands) == 1
    assert "--format standard" in invariant_commands[0] and "--format modern" in invariant_commands[0]
    assert not any("--full" in command or "pytest" in command for command in calls)


def test_joint_staging_rolls_back_both_formats_on_materialization_failure(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace
    import subprocess
    from mtgmeta import classifier_closure, catalog
    from mtgmeta.mtgo import publication, metadata, landing_editorial

    _repository(tmp_path)
    for fmt in ("standard", "modern"):
        _generate(tmp_path, fmt)
        landing = tmp_path / f"stats/{fmt}/mtgo/landing/current.json"
        document = json.loads(landing.read_text())
        document["accepted_revision"] = "joint-staging"
        _write(landing, document)
    before = {
        path.relative_to(tmp_path): path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file()
    }

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=b"", returncode=0),
    )
    monkeypatch.setattr(
        classifier_closure, "_protected_input_fingerprints", lambda *args: {}
    )
    monkeypatch.setattr(
        metadata, "rules_last_commit_iso", lambda *args: "2025-02-03T00:00:00Z"
    )
    monkeypatch.setattr(catalog, "write_catalog", lambda *args: None)
    monkeypatch.setattr(
        landing_editorial, "generate_public_name_contract", lambda *args: None
    )
    monkeypatch.setattr(
        classifier_closure, "inspect_format", lambda *args: {"state": "CURRENT"}
    )
    materialize = classifier_closure._materialize_with_rollback

    def fail_during_materialization(root, stage, paths, **kwargs):
        replacements = 0

        def replace(source, target):
            nonlocal replacements
            replacements += 1
            if replacements == 2:
                raise OSError("synthetic joint replacement failure")
            source.replace(target)

        materialize(root, stage, paths, replace_file=replace, **kwargs)

    monkeypatch.setattr(
        classifier_closure, "_materialize_with_rollback", fail_during_materialization
    )

    with pytest.raises(
        classifier_closure.ClassifierClosureError, match="was rolled back"
    ):
        publication.stage_publications(
            tmp_path, ("standard", "modern"), execute=True
        )

    assert {
        path.relative_to(tmp_path): path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file()
    } == before
