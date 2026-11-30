from datetime import date
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator

from mtgmeta.mtgo import landing


SYNTHETIC_WEEK = "2099-W02"
SYNTHETIC_TODAY = date.fromisocalendar(2099, 3, 2)
DIGEST = "a" * 64
FACT_DIGEST = "b" * 64
PICKUP_DIGEST = "d" * 64
ROOT = Path(__file__).resolve().parents[1]


def test_classifier_restatement_preserves_historical_feature_provenance(tmp_path, monkeypatch):
    from mtgmeta.mtgo import landing_editorial as editorial

    review_root = tmp_path / "reviews"
    review_root.mkdir()
    week = {"id": "2026-W41", "start": "2026-10-05", "end": "2026-10-11"}
    (review_root / "2026-W41.yaml").touch()
    review = {"format": "modern", "source": "mtgo", "week": week,
              "bindings": {"source_event_ids": ["123"]}}
    archive = {"format": "modern", "source": "mtgo", "week": week,
               "source_event_ids": ["123"], "classifier_digest": "historical",
               "features": {"items": [{"destination_id": "retained-deck"}]}}
    path = tmp_path / "stats/modern/mtgo/landing/features/2026-W41.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(archive))
    monkeypatch.setattr(editorial, "validate_name_catalog", lambda *a, **k: None)
    monkeypatch.setattr(editorial, "load_name_catalog", lambda *a: {})
    monkeypatch.setattr(editorial, "load_review_document", lambda *a: review)
    def reject_reclassification(*args, **kwargs):
        raise AssertionError("historical decks must not be reclassified")
    monkeypatch.setattr(editorial, "resolve_review_decks", reject_reclassification)
    index, weeks = landing._feature_archive_documents(
        tmp_path, "modern", review_root, tmp_path / "names.yaml", private=True,
        rules_digest="current", preserve_archives_before="2026-W42")
    assert weeks["2026-W41"] == archive
    assert index["weeks"][0]["feature_count"] == 1
    archive["source_event_ids"] = ["456"]
    path.write_text(json.dumps(archive))
    with pytest.raises(landing.MTGOLandingError, match="source binding changed"):
        landing._feature_archive_documents(
            tmp_path, "modern", review_root, tmp_path / "names.yaml", private=True,
            rules_digest="current", preserve_archives_before="2026-W42")


def test_classifier_restatement_keeps_only_published_historical_archive(tmp_path, monkeypatch):
    from mtgmeta.mtgo import landing_editorial as editorial

    review_root = tmp_path / "reviews"
    review_root.mkdir()
    weeks = {
        name: {"id": name, "start": "2026-10-05", "end": "2026-10-11"}
        for name in ("2026-W40", "2026-W41", "2026-W42")
    }
    for name in ("2026-W41", "2026-W42"):
        (review_root / f"{name}.yaml").touch()
    feature_root = tmp_path / "stats/modern/mtgo/landing/features"
    feature_root.mkdir(parents=True)
    entries = []
    for name in ("2026-W40", "2026-W41"):
        document = {"week": weeks[name], "source_event_ids": ["123"],
                    "features": {"items": [{"destination_id": name}]}}
        (feature_root / f"{name}.json").write_text(json.dumps(document))
        entries.append({"week": name, "file": f"{name}.json", "feature_count": 1})
    (feature_root / "index.json").write_text(json.dumps({
        "format": "modern", "source": "mtgo", "product": "mtgo-landing-features",
        "weeks": entries,
    }))
    monkeypatch.setattr(editorial, "validate_name_catalog", lambda *a, **k: None)
    monkeypatch.setattr(editorial, "load_name_catalog", lambda *a: {})
    monkeypatch.setattr(editorial, "load_review_document", lambda path, *_: {
        "format": "modern", "source": "mtgo", "week": weeks[path.stem],
        "bindings": {"source_event_ids": ["123"]},
    })
    monkeypatch.setattr(editorial, "resolve_review_decks", lambda *a, **k:
                        (_ for _ in ()).throw(AssertionError("historical decks must not be rebuilt")))

    index, documents = landing._feature_archive_documents(
        tmp_path, "modern", review_root, tmp_path / "names.yaml", private=True,
        rules_digest="current", preserve_archives_before="2026-W43")
    assert {entry["week"] for entry in index["weeks"]} == {"2026-W40", "2026-W41"}
    assert set(documents) == {"2026-W40", "2026-W41"}


def test_classifier_restatement_requires_identical_accepted_material():
    material = {
        field: {"value": field}
        for field in landing.CLASSIFIER_RESTATEMENT_MATERIAL_FIELDS
    }

    summary = [{"order": 1, "text": {"en": "same", "zh": "相同"}}]
    features = [
        {
            "archetype_id": "alpha",
            "headline": {"en": "Alpha", "zh": "阿尔法"},
            "positioning": {"en": "same", "zh": "相同"},
        }
    ]
    prior = {
        **material,
        "weekly_summary": {"items": summary},
        "features": {"items": features},
    }

    assert landing._classifier_restatement_preserves_accepted_material(
        {"classifier_digest", "machine_fact_digest", "bilingual_catalog_digest"},
        prior,
        dict(material),
        summary,
        features,
    )

    changed = dict(material)
    changed["environment"] = {"value": "changed"}
    assert not landing._classifier_restatement_preserves_accepted_material(
        {"classifier_digest"}, prior, changed, summary, features
    )

    renamed = [dict(features[0], headline={"en": "Renamed", "zh": "已改名"})]
    assert not landing._classifier_restatement_preserves_accepted_material(
        {"bilingual_catalog_digest"}, prior, material, summary, renamed
    )

    reclassified = [dict(features[0], archetype_id="beta")]
    assert not landing._classifier_restatement_preserves_accepted_material(
        {"classifier_digest"}, prior, material, summary, reclassified
    )


def test_no_event_document_is_schema_shaped_without_candidates(monkeypatch, tmp_path):
    from mtgmeta.mtgo import publication
    monkeypatch.setattr(publication, "resolve_scope", lambda *args: SimpleNamespace(
        week=date.fromisocalendar(2099, 2, 1)))
    context = SimpleNamespace(
        definition=SimpleNamespace(public=True),
        paths={"statistics": tmp_path / "stats"},
    )
    rules = SimpleNamespace(archetypes=())
    monkeypatch.setattr(landing, "load_mtgo_context", lambda *args, **kwargs: context)
    monkeypatch.setattr(landing, "load_rules_for_format", lambda *args, **kwargs: rules)
    monkeypatch.setattr(landing.stats, "load_all_events", lambda *args, **kwargs: [])
    monkeypatch.setattr(landing, "classifier_digest", lambda value: DIGEST)
    monkeypatch.setattr(
        landing.screening,
        "load_screening_policy",
        lambda *args, **kwargs: {"schema_version": "1.0"},
    )
    monkeypatch.setattr(
        landing,
        "load_visual_metadata",
        lambda *args, **kwargs: {
            "schema_version": "1.0",
            "formats": {"standard": {"parents": {}, "subtypes": {}}},
        },
    )

    review_status, document = landing.build_document(
        tmp_path,
        "standard",
        today=SYNTHETIC_TODAY,
    )

    assert review_status == "not_applicable"
    assert document["week"] == {
        "id": SYNTHETIC_WEEK,
        "start": date.fromisocalendar(2099, 2, 1).isoformat(),
        "end": date.fromisocalendar(2099, 2, 7).isoformat(),
    }
    assert document["state"] == "no_events"
    assert document["source_event_ids"] == []
    assert document["comparison"] == {
        "available": False,
        "unavailable_reason": "no_current_events",
    }
    assert document["environment"]["rows"] == []
    assert document["schema_version"] == "1.2.0"
    assert document["weekly_summary"] == {"week": SYNTHETIC_WEEK, "items": []}
    assert "observations" not in document
    assert document["features"]["items"] == []
    schema = json.loads(
        (ROOT / "schemas" / "mtgo-landing.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    assert list(Draft202012Validator(schema).iter_errors(document)) == []


def test_public_landing_schema_admits_maintained_formats_without_opening_format_enum():
    schema = json.loads(
        (ROOT / "schemas" / "mtgo-landing.schema.json").read_text(encoding="utf-8")
    )
    historical_format_rule, current_format_rule = schema["allOf"][:2]

    assert historical_format_rule["if"]["properties"]["schema_version"]["enum"] == [
        "1.0.0",
        "1.1.0",
    ]
    historical_formats = historical_format_rule["then"]["properties"]["format"]["enum"]
    assert historical_formats == [
        "standard",
        "modern",
        "pauper",
        "pioneer",
    ]
    assert current_format_rule["if"]["properties"]["schema_version"]["const"] == "1.2.0"
    assert current_format_rule["then"]["properties"]["format"]["enum"] == [*historical_formats, "legacy"]


def test_cross_field_population_mismatch_fails_closed():
    document = json.loads(
        (ROOT / "stats" / "standard" / "mtgo" / "landing" / "current.json").read_text(
            encoding="utf-8"
        )
    )
    document["environment"]["other_classified"]["current"]["count"] += 1

    with pytest.raises(landing.MTGOLandingError, match="decomposition"):
        landing.validate_document(document)


def test_weekly_summary_duplicate_order_fails_closed():
    document = json.loads(
        (ROOT / "stats" / "standard" / "mtgo" / "landing" / "current.json").read_text(
            encoding="utf-8"
        )
    )
    document["schema_version"] = "1.1.0"
    document.pop("observations", None)
    document["weekly_summary"] = {
        "week": document["week"]["id"],
        "items": [
            {"order": 1, "text": {"zh": "甲", "en": ""}, "deck_links": []},
            {"order": 1, "text": {"zh": "乙", "en": ""}, "deck_links": []},
        ],
    }
    document["review_binding"]["pickup_document_digest"] = PICKUP_DIGEST
    document["review_binding"]["summary_fact_digest"] = FACT_DIGEST

    with pytest.raises(landing.MTGOLandingError, match="summary order"):
        landing.validate_document(document)


def test_weekly_summary_link_without_exact_feature_fails_closed():
    document = json.loads(
        (ROOT / "stats" / "standard" / "mtgo" / "landing" / "current.json").read_text(
            encoding="utf-8"
        )
    )
    # A valid published week may contain no links; construct the broken link
    # explicitly so the test exercises validation rather than editorial choices.
    deck_id = "a" * 20
    token = "deck:" + deck_id
    deck = {"archetype_id": "test-deck", "display_name": "Test Deck",
            "event_id": document["source_event_ids"][0], "deck_id": deck_id,
            "deck_fingerprint_sha256": DIGEST, "player": "Player", "final_rank": 1,
            "starttime": document["week"]["start"]}
    document["weekly_summary"]["items"] = [{"order": 1, "text": {"zh": token, "en": token},
        "deck_links": [{"order": 1, "token": token, "label": landing._summary_deck_labels(deck), "deck": deck}]}]
    document["features"]["items"] = []

    with pytest.raises(landing.MTGOLandingError, match="no exact reviewed feature"):
        landing.validate_document(document)


def test_legacy_1_1_landing_remains_valid_without_feature_destinations():
    document = json.loads(
        (ROOT / "stats" / "standard" / "mtgo" / "landing" / "current.json").read_text(
            encoding="utf-8"
        )
    )
    document["schema_version"] = "1.1.0"
    for item in document["features"]["items"]:
        item.pop("destination_id")

    landing.validate_document(document)


def test_deck_link_catalog_keeps_every_top8_deck_independent_of_review_inputs():
    records = []
    for rank in range(1, 9):
        records.append(
            {
                "is_top8": True,
                "event_id": "100",
                "deck_id": f"deck-{rank}",
                "archetype_id": "example-parent",
                "archetype": "Example Parent",
                "player": f"Player {rank}",
                "final_rank": rank,
                "starttime": "2026-08-10 00:00:00.0",
                "main_deck": [{"name": f"Card {rank}", "qty": 60}],
                "side_deck": [],
            }
        )

    catalog = landing._deck_link_catalog(records)

    assert len(catalog) == 8
    assert [item["final_rank"] for item in catalog] == list(range(1, 9))
    assert catalog[0]["link_id"] == "deck:deck-1"


def test_pages_selection_excludes_all_private_landing_review_files(
    monkeypatch, tmp_path
):
    import build_pages_artifact

    monkeypatch.setattr(
        build_pages_artifact,
        "load_format_registry",
        lambda *args, **kwargs: SimpleNamespace(
            formats=(SimpleNamespace(id="standard", public=True),)
        ),
    )
    monkeypatch.setattr(
        build_pages_artifact,
        "build_catalog",
        lambda *args, **kwargs: {"formats": []},
    )

    for relative in (
        "stats/standard/mtgo/landing/current.json",
        "stats/standard/mtgo/landing/features/index.json",
        f"stats/standard/mtgo/landing/features/{SYNTHETIC_WEEK}.json",
        f"stats/standard/mtgo/pickup/{SYNTHETIC_WEEK}.json",
        f"stats/standard/mtgo/pickup/candidates_{SYNTHETIC_WEEK}.yaml",
        f"stats/standard/mtgo/pickup/base_reference_{SYNTHETIC_WEEK}.yaml",
        "stats/standard/mtgo/pickup/known_archetypes.json",
        f"stats/standard/mtgo/landing/review/candidates_{SYNTHETIC_WEEK}.yaml",
        f"stats/standard/mtgo/landing/review/base_reference_{SYNTHETIC_WEEK}.yaml",
        f"stats/standard/mtgo/landing/review/{SYNTHETIC_WEEK}.yaml",
        "stats/standard/mtgo/landing/review/known_archetypes.json",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    (tmp_path / "stats" / "catalog.json").write_text(
        json.dumps({"formats": []}), encoding="utf-8"
    )
    (tmp_path / "index.html").write_text("ok", encoding="utf-8")
    config = {
        "site_files": ["index.html"],
        "site_directories": ["stats"],
        "excluded_patterns": [
                "stats/*/mtgo/pickup/base_reference_*.yaml",
                "stats/*/mtgo/pickup/candidates_*.yaml",
                "stats/*/mtgo/pickup/known_archetypes.json",
                "stats/*/mtgo/landing/review/*",
            ],
    }

    selected = build_pages_artifact.publication_paths(tmp_path, config)

    assert "stats/standard/mtgo/landing/current.json" in selected
    assert "stats/standard/mtgo/landing/features/index.json" in selected
    assert f"stats/standard/mtgo/landing/features/{SYNTHETIC_WEEK}.json" in selected
    assert f"stats/standard/mtgo/pickup/{SYNTHETIC_WEEK}.json" in selected
    assert not any("candidates_" in path for path in selected)
    assert not any("base_reference_" in path for path in selected)
    assert not any(path.endswith("known_archetypes.json") for path in selected)
    assert not any("/landing/review/" in path for path in selected)


def test_production_candidate_admits_latest_and_bounded_feature_archive_only():
    from validate_production_candidate import _allowed_new_path

    formats = ("standard", "modern")
    assert _allowed_new_path(
        "stats/standard/mtgo/landing/current.json", formats, formats
    )
    assert _allowed_new_path(
        "stats/standard/mtgo/landing/features/index.json", formats, formats
    )
    assert _allowed_new_path(
        f"stats/standard/mtgo/landing/features/{SYNTHETIC_WEEK}.json", formats, formats
    )
    assert not _allowed_new_path(
        f"stats/standard/mtgo/landing/{SYNTHETIC_WEEK}.json", formats, formats
    )
    assert not _allowed_new_path(
        f"stats/standard/mtgo/landing/candidates_{SYNTHETIC_WEEK}.yaml", formats, formats
    )
    assert _allowed_new_path(
        f"stats/standard/mtgo/landing/review/candidates_{SYNTHETIC_WEEK}.yaml",
        formats,
        formats,
    )
    assert _allowed_new_path(
        f"stats/standard/mtgo/landing/review/base_reference_{SYNTHETIC_WEEK}.yaml",
        formats,
        formats,
    )
    assert not _allowed_new_path(
        f"stats/standard/mtgo/landing/review/{SYNTHETIC_WEEK}.yaml", formats, formats
    )
    assert not _allowed_new_path(
        f"stats/standard/mtgo/landing/features/candidates_{SYNTHETIC_WEEK}.yaml",
        formats,
        formats,
    )


def test_production_candidate_admits_only_pinned_landing_week_dependencies():
    from validate_production_candidate import _allowed_new_path

    collection_formats = ("legacy", "standard", "modern")
    product_formats = ("standard", "modern")
    for name in ("range", "environment_decks", "feature_decks", "completeness"):
        assert _allowed_new_path(
            f"stats/standard/mtgo/landing/weeks/{SYNTHETIC_WEEK}/{name}.json",
            collection_formats, product_formats,
        )
    for path in (
        f"stats/legacy/mtgo/landing/weeks/{SYNTHETIC_WEEK}/range.json",
        "stats/standard/mtgo/landing/weeks/latest/range.json",
        f"stats/standard/mtgo/landing/weeks/{SYNTHETIC_WEEK}/review.yaml",
        f"stats/standard/mtgo/landing/weeks/{SYNTHETIC_WEEK}/extra.json",
        f"stats/standard/mtgo/landing/weeks/{SYNTHETIC_WEEK}/nested/range.json",
    ):
        assert not _allowed_new_path(path, collection_formats, product_formats)


def test_production_candidate_admits_only_public_bilingual_name_contract():
    from validate_production_candidate import _allowed_new_path, _allowed_path

    collection_formats = ("legacy", "standard", "modern")
    product_formats = ("standard", "modern")
    for predicate in (_allowed_path, _allowed_new_path):
        assert predicate(
            "stats/standard/archetype_names.json",
            collection_formats,
            product_formats,
        )
        assert predicate(
            "stats/modern/archetype_names.json",
            collection_formats,
            product_formats,
        )
        for rejected_path in (
            "stats/legacy/archetype_names.json",
            "stats/standard/archetype_name.json",
            "stats/standard/archetype_names.yaml",
            "stats/standard/archetype_names/extra.json",
            "reports/standard/archetype_names.json",
        ):
            assert not predicate(
                rejected_path,
                collection_formats,
                product_formats,
            )
def test_landing_cli_requires_the_explicit_format_capability(monkeypatch, tmp_path):
    from mtgmeta.mtgo import __main__ as mtgo_cli

    calls = []

    def run(args, root, registry):
        calls.append((args.format_id, root, registry))
        return 0

    monkeypatch.setitem(mtgo_cli.RUNNERS, "build-landing", run)

    result = mtgo_cli.main(
        [
            "--root",
            str(tmp_path),
            "--registry",
            str(ROOT / "configs" / "formats.yaml"),
            "--format",
            "modern",
            "build-landing",
        ]
    )

    assert result == 0
    assert calls == [
        (
            "modern",
            tmp_path.resolve(),
            (ROOT / "configs" / "formats.yaml").resolve(),
        )
    ]


def test_landing_cli_reports_pending_summary_review_without_count_lookup(
    monkeypatch, tmp_path, capsys
):
    from mtgmeta.mtgo import __main__ as mtgo_cli

    monkeypatch.setattr(
        mtgo_cli.landing,
        "generate",
        lambda *args, **kwargs: {
            "status": "summary_review_required",
            "path": tmp_path / "current.json",
            "week": SYNTHETIC_WEEK,
            "feature_count": 0,
            "summary_count": 0,
        },
    )

    result = mtgo_cli._run_landing(
        SimpleNamespace(
            format_id="standard",
            review_directory=None,
            name_catalog=None,
            private_output=None,
            visuals=None,
            week=None,
        ),
        tmp_path,
        tmp_path / "formats.yaml",
    )

    assert result == 0
    assert "preserved for explicit summary review" in capsys.readouterr().out


def test_existing_frontend_keeps_landing_in_the_accepted_product_order():
    source = (ROOT / "assets" / "js" / "phase8" / "app-core.js").read_text(
        encoding="utf-8"
    )

    assert "item.available && PRODUCT_ORDER.includes(item.id)" in source
    product_order = source.split("const PRODUCT_ORDER = [", 1)[1].split("];", 1)[0]
    assert '"mtgo-landing"' in product_order


def test_classifier_restatement_packet_preserves_selected_content_and_scope():
    from copy import deepcopy
    from mtgmeta.mtgo import landing

    before = {"kind": "content", "format": "legacy", "week": "2026-W44",
              "dimensions": {"copy.zh": "保留正文", "copy.en": "Retained copy", "features": ["deck:abc"],
                             "visual.cards": ["Existing Card"]},
              "bindings": {"source_event_ids": ["one"], "selection_policy_digest": "same", "classifier_digest": "old",
                           "machine_fact_digest": "old", "link_catalog_digest": "old", "material_digest": "old"}}
    after = deepcopy(before)
    for key in ("classifier_digest", "machine_fact_digest", "link_catalog_digest", "material_digest"):
        after["bindings"][key] = "new"
    assert landing._classifier_restatement_preserves_content_packet(before, after)
    for field, value in [("copy.zh", "新正文"), ("features", ["deck:def"]), ("visual.cards", ["Changed Card"])]:
        changed = deepcopy(after)
        changed["dimensions"][field] = value
        assert not landing._classifier_restatement_preserves_content_packet(before, changed)
    for field, value in [("source_event_ids", ["one", "two"]), ("selection_policy_digest", "changed")]:
        changed = deepcopy(after)
        changed["bindings"][field] = value
        assert not landing._classifier_restatement_preserves_content_packet(before, changed)


def test_empty_page_restatement_can_recompute_only_historical_reference_counts():
    from copy import deepcopy
    from mtgmeta.mtgo.landing import _classifier_restatement_preserves_environment

    before = {"rows": [{"archetype_id": "alpha", "current": {"count": 10, "share": .5},
                        "previous_week": {"count": 8, "share": .4}}],
              "other_classified": {"current": {"count": 10, "share": .5},
                                   "previous_week": {"count": 12, "share": .6}}}
    after = deepcopy(before)
    after["rows"][0]["previous_week"] = {"count": 9, "share": .45}
    after["other_classified"]["previous_week"] = {"count": 11, "share": .55}
    assert _classifier_restatement_preserves_environment(before, after, has_editorial=False)
    assert not _classifier_restatement_preserves_environment(before, after, has_editorial=True)
    after["rows"][0]["current"]["count"] = 11
    assert not _classifier_restatement_preserves_environment(before, after, has_editorial=False)
    after = deepcopy(before)
    after["rows"][0]["archetype_id"] = "beta"
    assert not _classifier_restatement_preserves_environment(before, after, has_editorial=False)
