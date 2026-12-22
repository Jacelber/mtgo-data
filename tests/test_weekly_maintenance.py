from copy import deepcopy
import json

import pytest

from tools import weekly_maintenance as workflow
from mtgmeta.mtgo import review_submission as submissions


@pytest.fixture
def inputs(tmp_path):
    deck = {"token": "deck:00000000000000000001", "event_id": "1", "final_rank": 1,
            "deck_fingerprint_sha256": "a" * 64, "parent_id": "test", "subtype_id": None,
            "main_deck": [{"name": name, "qty": 4} for name in ("A", "B", "C", "D", "E")], "side_deck": []}
    source = {"format": "pioneer", "week": {"id": "2026-W39"}, "bindings": {"classifier_digest": "fixed"},
              "all_top8": [deck], "review": {"features": {"explicit_empty": True, "items": []},
              "top_copy": {"items": [{"order": 1, "text": {"zh": "用户原文", "en": "Owner text"}}]}}}
    page = {"format": "pioneer", "week": {"id": "2026-W39"}, "classifier": {"digest": "fixed"},
            "environment": {"rows": [{"archetype_id": "test", "display_name": "Test",
                                      "key_cards": [{"name": "A"}, {"name": "B"}]}]}}
    workflow.write(tmp_path / "stats/pioneer/mtgo/landing/current.json", page)
    return tmp_path, source, page


def test_displayed_default_requires_actual_page_not_configuration(inputs):
    root, source, page = inputs
    state = workflow.inventory(root, source, page)
    assert state["required_user"] == []
    assert workflow.inventory(root, source)["new_types"] == ["test"]
    changed = deepcopy(page)
    changed["environment"]["rows"][0]["key_cards"][0]["name"] = "C"
    assert workflow.inventory(root, source, changed)["environment"][0]["status"] == "changed"


def test_no_feature_does_not_waive_chinese(inputs):
    root, source, page = inputs
    source["review"]["top_copy"]["items"] = []
    assert workflow.inventory(root, source, page)["required_user"] == ["Landing 中文正文"]
    source["review"]["features"].pop("explicit_empty")
    assert "Feature 有无及选择" in workflow.inventory(root, source, page)["required_user"]


def test_owner_reviewed_empty_copy_is_complete_but_blank_paragraph_is_not(inputs):
    root, source, page = inputs
    source["review"]["top_copy"] = {"reviewed": True, "items": []}
    assert workflow.inventory(root, source, page)["required_user"] == []
    source["review"]["top_copy"]["items"] = [{"order": 1, "text": {"zh": "", "en": ""}}]
    assert workflow.inventory(root, source, page)["required_user"] == ["Landing 中文正文"]


def test_explicit_representatives_reused_without_claiming_historical_display(inputs):
    root, source, page = inputs
    confirmed = {"format": "pioneer", "week": "2026-W39", "entries": [{
        "archetype_id": "test", "display_name": "Test", "cards": ["A", "B"],
        "evidence": "Owner explicitly selected this ordered pair in the current delivery"}]}
    source["review"]["top_copy"]["items"] = []
    state = workflow.inventory(root, source, confirmed=confirmed)
    assert state["environment"][0]["status"] == "confirmed_configuration_reused"
    assert state["required_user"] == ["Landing 中文正文"]
    assert workflow.inventory(root, source)["environment"][0]["status"] == "not_previously_displayed"
    for changed in (["B", "A"], ["A", "C"]):
        confirmed["entries"][0]["cards"] = changed
        assert "环境栏 test" in workflow.inventory(root, source, confirmed=confirmed)["required_user"][-1]
    confirmed["entries"][0]["cards"] = ["A", "B"]
    confirmed["entries"][0]["display_name"] = "Different name"
    assert "环境栏 test" in workflow.inventory(root, source, confirmed=confirmed)["required_user"][-1]
    confirmed["entries"][0]["evidence"] = ""
    with pytest.raises(ValueError, match="evidence"):
        workflow.inventory(root, source, confirmed=confirmed)
    confirmed["format"] = "modern"
    with pytest.raises(ValueError, match="another scope"):
        workflow.inventory(root, source, confirmed=confirmed)


def test_feature_membership_and_missing_copy_are_independent(inputs):
    root, source, page = inputs
    source["review"]["features"] = {"items": [{"destination_id": source["all_top8"][0]["token"],
        "parent_id": "test", "subtype_id": None, "category": "new_deck",
        "featured_cards": ["A", "B", "C", "NOT IN DECK"], "positioning": {}}]}
    state = workflow.inventory(root, source, page)
    assert len(state["errors"]) == 1 and "第4张" in state["errors"][0]
    assert "F1: Feature 中文说明" in state["required_user"]
    assert "F1: Feature 英文草稿" in state["machine_pending"]
    assert source["review"]["features"]["items"][0]["featured_cards"][-1] == "NOT IN DECK"


def test_aliases_survive_removal_without_rebinding(inputs):
    root, source, page = inputs
    first = workflow.inventory(root, source, page)
    source["all_top8"][0]["deck_fingerprint_sha256"] = "b" * 64
    revised = workflow.inventory(root, source, page, first)
    assert list(revised["active_aliases"].values()) == ["F2"]
    assert revised["aliases"]["F1"] == first["aliases"]["F1"]
    assert workflow.inventory(root, source, page, revised)["aliases"] == revised["aliases"]


def test_changed_candidate_facts_get_new_reference(inputs):
    root, source, page = inputs
    first = workflow.inventory(root, source, page)
    source["candidate_evidence"] = [{"token": source["all_top8"][0]["token"],
                                     "reasons": [{"type": "share_increase", "delta_pp": 8}]}]
    revised = workflow.inventory(root, source, page, first)
    assert list(revised["active_aliases"].values()) == ["F2"]
    assert revised["aliases"]["F1"] == first["aliases"]["F1"]


def test_scope_mismatch_rejected(inputs):
    root, source, page = inputs
    page["format"] = "modern"
    with pytest.raises(ValueError, match="another format"):
        workflow.inventory(root, source, page)
    source["bindings"]["classifier_digest"] = "changed"
    with pytest.raises(ValueError, match="binding"):
        workflow.inventory(root, source)


def test_preparation_links_bilingual_body_and_preserves_owner_scope(inputs):
    _, source, _ = inputs
    source['review']['top_copy']['items'][0]['text'] = {
        'zh': '苏勒台掘坟带颤栗再现：[deck:00000000000000000001]',
        'en': 'Sultai Reanimator with Dread Return: [deck:00000000000000000001]'}
    original = deepcopy(source)
    catalog = {'Dread Return': {'zh_name': '颤栗再现'}, 'Exhume': {'zh_name': '掘坟'}}
    result, _ = workflow.prepare_body_links(source, catalog, {'names': [
        {'format': 'pioneer', 'chinese': '苏勒台掘坟', 'english': 'Sultai Reanimator'}]})
    assert source == original
    assert result['all_top8'] == source['all_top8'] and result['bindings'] == source['bindings']
    assert result['review']['features'] == source['review']['features']
    assert result['review']['top_copy']['items'][0]['text']['zh'] == (
        '苏勒台掘坟带[[card:Dread Return|颤栗再现]]：deck:00000000000000000001')
    assert result['review']['top_copy']['items'][0]['text']['en'].count('[[card:') == 1


def test_body_check_rejects_missing_links_even_when_page_contains_no_tokens(inputs):
    root, source, _ = inputs
    source['review']['top_copy']['items'][0]['text'] = {'zh': '颤栗再现', 'en': 'Dread Return'}
    workflow.write(root / 'source.json', source)
    workflow.write(root / 'preparation.json', {'names': {'names': []}})
    workflow.write(root / 'site/assets/card-localization/cards.json', {'Dread Return': {'zh_name': '颤栗再现'}})
    page_path = root / 'site/stats/pioneer/mtgo/landing/current.json'
    workflow.write(page_path, {'weekly_summary': {'items': source['review']['top_copy']['items']}})
    with pytest.raises(ValueError, match='body links differ'):
        workflow.check_prepared_body(root)
    prepared, _ = workflow.prepare_body_links(source, {'Dread Return': {'zh_name': '颤栗再现'}}, {'names': []})
    workflow.write(page_path, {'weekly_summary': {'items': prepared['review']['top_copy']['items']}})
    workflow.check_prepared_body(root)


def test_owner_input_is_not_later_page_or_english_acceptance():
    packet = submissions.make_packet("content", "pauper", "2026-W39",
        {"copy.zh": [{"order": 1, "text": "原文"}], "copy.en": [], "visual.feature.a": {}}, bindings={})
    values = {"copy.zh": packet["dimensions"]["copy.zh"]}
    envelope = workflow.record_input(packet, values, evidence="user-message:1", accepted_on="2026-09-30")
    assert submissions.decision_state(packet, envelope["decisions"])["accepted"] == ["copy.zh"]
    assert envelope["decisions"]["owner_input"]["values"] == values
    with pytest.raises(ValueError, match="Chinese only"):
        workflow.record_input(packet, {"copy.en": []}, evidence="user-message:1", accepted_on="2026-09-30")
    with pytest.raises(ValueError, match="differs"):
        workflow.record_input(packet, {"copy.zh": []}, evidence="user-message:1", accepted_on="2026-09-30")


def test_copy_on_write_preserves_base(tmp_path):
    base, candidate = tmp_path / "base.json", tmp_path / "candidate.json"
    workflow.write(base, {"value": 1})
    workflow.link_or_copy(base, candidate)
    workflow.write(candidate, {"value": 2})
    assert workflow.read(base) == {"value": 1}
    assert workflow.read(candidate) == {"value": 2}


def test_json_write_uses_portable_line_endings(tmp_path):
    destination = tmp_path / "content.json"
    workflow.write(destination, {"text": "第一行\nsecond line"})
    payload = destination.read_bytes()
    assert b"\r\n" not in payload
    assert payload.endswith(b"\n")
    assert workflow.read(destination) == {"text": "第一行\nsecond line"}


def test_submitted_directory_never_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "require_private_output", lambda root, path: None)
    with pytest.raises(ValueError, match="Snapshot exists"):
        workflow.new_output(tmp_path, tmp_path)


def test_fixed_facts_work_while_old_landing_is_preserved(inputs):
    root, source, page = inputs
    old = deepcopy(page)
    old["week"]["id"] = "2026-W38"
    workflow.write(root / "stats/pioneer/mtgo/landing/current.json", old)
    facts = {"page": page, "bindings": source["bindings"], "environment_decks": source["all_top8"]}
    assert workflow.inventory(root, source, old, facts=facts)["required_user"] == []
    assert workflow.read(root / "stats/pioneer/mtgo/landing/current.json")["week"]["id"] == "2026-W38"
    facts["bindings"] = {"classifier_digest": "another"}
    with pytest.raises(ValueError, match="scope differs"):
        workflow.inventory(root, source, old, facts=facts)


def test_environment_web_includes_non_top8_full_decks(inputs):
    root, source, page = inputs
    ninth = deepcopy(source["all_top8"][0])
    ninth["final_rank"] = 9
    ninth["main_deck"] = [{"name": "Only in high-score deck", "qty": 2}]
    facts = {"page": page, "bindings": source["bindings"], "environment_decks": [ninth]}
    text = workflow.render_inventory(workflow.inventory(root, source, facts=facts))
    payload = json.loads(text.split('<script id="review-data" type="application/json">')[1].split('</script>')[0])
    assert payload['material']['environment'][0]['decks'] == [ninth]
    assert payload['material']['all_top8'] == source['all_top8']


def test_review_carrier_retains_missing_zones_references_and_private_packets():
    material = {'format': 'modern', 'week': '2026-W40', 'blocked': [], 'members': [
        {'source': 'melee', 'events': ['123'], 'records': [
            {'reference': 'melee:123:p1', 'rank': 462, 'main_deck': None, 'sideboard': [],
             'player': '</script><script>alert(1)</script>', 'identity': {}}],
         'unavailable': [{'participant_id': 'p2'}], 'packet': {'digest': 'retained'}}]}
    text = workflow.render_classification(material)
    embedded = text.split('<script id="review-data" type="application/json">')[1].split('</script>')[0]
    assert '</script>' not in embedded
    assert json.loads(embedded)['material'] == material


def test_regional_acceptance_cannot_cover_a_different_or_unaccepted_page():
    before = submissions.make_packet("preview", "pauper", "2026-W39", {"final_page": {"value": 1}}, bindings={})
    after = submissions.make_packet("preview", "pauper", "2026-W39", {"final_page": {"value": 2}}, bindings={})
    receipt = submissions.record_decision(before, None, ["final_page"], evidence="test-owner-before",
        accepted_on="2026-09-30", entrypoint="http://localhost/before")
    old = {"submission": before, "decisions": receipt}
    check = {"state": "passed", "preview_digest": after["digest"], "only_feature": "deck:one"}
    delta = {"before": before, "after": after, "state": "feature_cards_only", "changed_features": ["deck:one"]}
    kw = {"evidence": "test-owner-region", "accepted_on": "2026-09-30", "entrypoint": "http://localhost/after"}
    accepted = workflow.accept_page(after, check, previous=old, delta=delta, **kw)
    assert submissions.decision_state(after, accepted["decisions"])["pending"] == []
    assert accepted["decisions"]["scoped_page_continuation"]["previous"] == old
    with pytest.raises(ValueError, match="prior accepted"):
        workflow.accept_page(after, check, **kw)
    with pytest.raises(ValueError, match="does not bind"):
        workflow.accept_page(before, check, **kw)
    delta["state"] = "wider_change"
    with pytest.raises(ValueError, match="prior accepted"):
        workflow.accept_page(after, check, previous=old, delta=delta, **kw)


def test_owner_input_keeps_unchanged_english_decision():
    packet = submissions.make_packet("content", "pauper", "2026-W39",
        {"copy.zh": "原文", "copy.en": "Translation"}, bindings={})
    prior = submissions.record_decision(packet, None, ["copy.en"], evidence="owner-english",
        accepted_on="2026-09-30", entrypoint="http://localhost/accepted")
    result = workflow.record_input(packet, {"copy.zh": "原文"}, previous=prior,
        evidence="owner-original", accepted_on="2026-09-30")
    assert submissions.decision_state(packet, result["decisions"])["pending"] == []
    assert result["decisions"]["decisions"]["copy.en"] == prior["decisions"]["copy.en"]


def test_card_localization_uses_only_unambiguous_selected_deck_names(inputs):
    _, source, _ = inputs
    source["review"]["features"] = {"items": [{"destination_id": source["all_top8"][0]["token"],
        "featured_cards": ["甲", "B", "C", "D"]}]}
    revised, changes = workflow.normalize_selected_cards(source, {"A": {"zh_name": "甲"}})
    assert revised["review"]["features"]["items"][0]["featured_cards"] == ["A", "B", "C", "D"]
    assert source["review"]["features"]["items"][0]["featured_cards"][0] == "甲"
    assert changes[0]["input"] == "甲"
    with pytest.raises(ValueError, match="Ambiguous"):
        workflow.normalize_selected_cards(source, {"A": {"zh_name": "甲"}, "B": {"zh_name": "甲"}})


def test_retained_catalog_cannot_drift_behind_same_binding(inputs):
    root, source, page = inputs
    source["bindings"]["link_catalog_digest"] = workflow.editorial.document_digest(source["all_top8"])
    source["all_top8"][0]["main_deck"][0]["qty"] = 3
    with pytest.raises(ValueError, match="catalog changed"):
        workflow.inventory(root, source, page)


def test_displayed_policy_accepts_only_unchanged_visual_and_names(tmp_path, monkeypatch):
    workflow.write(tmp_path / "stats/pioneer/mtgo/landing/current.json", {
        "environment": {"rows": [{"archetype_id": "test", "key_cards": [{"name": "A"}]}]}})
    workflow.write(tmp_path / "stats/pioneer/archetype_names.json", {
        "names": [{"identity_id": "test", "display": {"zh": "测试", "en": "Test"}}]})
    monkeypatch.setattr(submissions, "visual_colors", lambda *_: {"test": ["U"]})
    dimensions = {"visual.environment.test": {"colors": ["U"], "cards": ["A"]},
                  "name.pioneer|test|none.zh": "测试", "name.pioneer|test|none.en": "Test"}
    packet = submissions.make_packet("content", "pioneer", "2026-W39", dimensions, bindings={})
    kw = {"evidence": "standing-owner-policy", "accepted_on": "2026-09-30"}
    result = workflow.adopt_displayed(packet, tmp_path, **kw)
    assert submissions.decision_state(packet, result["decisions"])["accepted"] == ["visual.environment.test"]
    dimensions["visual.environment.test"]["colors"] = ["R"]
    changed = submissions.make_packet("content", "pioneer", "2026-W39", dimensions, bindings={})
    assert workflow.adopt_displayed(changed, tmp_path, **kw)["decisions"]["displayed_environment_policy"]["keys"] == []


def test_data_generation_preserves_reviewed_facts_when_upstream_has_a_revision(tmp_path, monkeypatch):
    from mtgmeta import classifier_closure as closure, classifier_preparation as preparation

    facts = tmp_path / "src/mtgmeta/data/classifier_card_facts.json"
    reviewed = {"version": "owner-reviewed", "card": "Hit It!"}
    workflow.write(facts, reviewed)
    calls = []

    def prepare(root, formats, *, refresh=True):
        calls.append((root, formats))
        if refresh:
            workflow.write(facts, {"version": "later-upstream-revision", "card": "Hit It!"})

    monkeypatch.setattr(workflow, "require_private_output", lambda *_: None)
    monkeypatch.setattr(preparation, "prepare_repository_facts", prepare)
    monkeypatch.setattr(closure, "current_melee_sync", lambda *_: [])
    monkeypatch.setattr(closure, "validate_current_melee", lambda *_: None)
    monkeypatch.setattr(closure, "_protected_input_fingerprints", lambda *_: {})
    plan = {"week": "2026-W47", "mtgo_formats": [], "melee": [
        {"format": "modern", "event_id": "434455", "steps": []}]}

    workflow.stage_data(tmp_path, plan)

    assert calls == [(tmp_path, ["modern"])]
    assert workflow.read(facts) == reviewed


def test_data_wrapper_orders_existing_producers_and_binds_resume(tmp_path, monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from mtgmeta import classifier_closure as closure
    from mtgmeta.melee import classification, opportunities, stats, matchup, publish
    from mtgmeta.mtgo import publication
    calls = []
    monkeypatch.setattr(workflow, "require_private_output", lambda *_: None)
    monkeypatch.setattr(publication, "resolve_scope", lambda *_: SimpleNamespace(week=date(2026, 9, 21)))
    monkeypatch.setattr("mtgmeta.mana_identity.require_rule_mana_identities", lambda *_: calls.append("colors"))
    monkeypatch.setattr(closure, "_protected_input_fingerprints", lambda *_: {})
    for name, module in (("classification", classification), ("opportunities", opportunities), ("stats", stats), ("matchup", matchup), ("publish", publish)):
        monkeypatch.setattr(module, "main", lambda args, name=name: calls.append(name) or 0)
    def stage(root, formats, **kwargs):
        calls.append(("stage", formats, kwargs))
        return {"stage": str(tmp_path / "staged")}
    monkeypatch.setattr(publication, "stage_publications", stage)
    plan = {"week": "2026-W39", "mtgo_formats": ["modern"], "melee": [{
        "format": "modern", "event_id": "405588", "steps": ["publish", "stats", "classification", "matchup", "opportunities"]}]}
    result = workflow.stage_data(tmp_path, plan)
    assert calls[:-1] == ["colors", "classification", "opportunities", "stats", "matchup", "publish"]
    assert calls[-1][2]["prepared_scopes"]["modern"].week == date(2026, 9, 21)
    assert calls[-1][2]["include_landing"] is calls[-1][2]["execute"] is False
    assert calls[-1][2]["resume_stage"] is None
    calls.clear()
    resumed = workflow.stage_data(tmp_path, plan, tmp_path / "staged", result)
    assert len(calls) == 2 and calls[0] == "colors" and calls[1][0] == "stage"
    assert resumed["reused_melee"] == result["melee_completed"]
    with pytest.raises(ValueError, match="same plan"):
        workflow.stage_data(tmp_path, {**plan, "melee": []}, tmp_path / "staged", result)
    assert len(calls) == 2
    calls.clear()
    monkeypatch.setattr(classification, "main", lambda args: 1)
    implementation = tmp_path / "src/mtgmeta/melee/classification.py"
    implementation.parent.mkdir(parents=True, exist_ok=True)
    implementation.write_text("# changed generation implementation\n")
    with pytest.raises(ValueError, match="classification failed"):
        workflow.stage_data(tmp_path, plan)
    assert calls == ["colors"]  # No stats, MTGO stage, or delivery after failure.


@pytest.mark.parametrize("change_source", [False, True])
def test_new_melee_catalog_entry_preserves_retained_source(tmp_path, monkeypatch, change_source):
    from pathlib import Path
    from mtgmeta import classifier_closure as closure
    from mtgmeta.melee import publish

    raw = Path("data_raw/melee/484136/snapshot/tournament.json")
    workflow.write(tmp_path / raw, {"unchanged": True})
    workflow.write(tmp_path / raw.with_name("manifest.json"), {})
    workflow.write(tmp_path / "data/legacy/melee/events/484136.json", {
        "metadata": {"event_id": "484136", "constructed_format": "legacy"},
        "provenance": {"raw_artifacts": [{"path": raw.as_posix()}]},
    })
    monkeypatch.setattr(workflow, "require_private_output", lambda *_: None)
    monkeypatch.setattr(closure, "validate_current_melee", lambda *_: None)

    def publish_event(_args):
        workflow.write(tmp_path / "stats/legacy/melee/index.json", {"events": [{"event_id": "484136"}]})
        if change_source:
            workflow.write(tmp_path / raw, {"unchanged": False})
        return 0

    monkeypatch.setattr(publish, "main", publish_event)
    plan = {"week": "2026-W48", "mtgo_formats": [], "melee": [
        {"format": "legacy", "event_id": "484136", "steps": ["publish"]}]}

    if change_source:
        with pytest.raises(ValueError, match="Source facts or reviewed input changed"):
            workflow.stage_data(tmp_path, plan)
    else:
        result = workflow.stage_data(tmp_path, plan)
        assert raw.as_posix() in result["input_fingerprints"]["legacy"]


def test_current_cohort_is_completed_even_when_plan_omits_events(tmp_path, monkeypatch):
    from mtgmeta import classifier_closure as closure
    monkeypatch.setattr(workflow, "require_private_output", lambda *_: None)
    calls = []
    stale = [{"format": "modern", "event_id": event, "steps": ["classification", "opportunities", "stats", "matchup", "publish"]}
             for event in ("434455", "471573")]
    monkeypatch.setattr(closure, "current_melee_sync", lambda *_: list(stale))
    def generate(root, format_id, *, event_ids):
        calls.append((format_id, event_ids))
        stale.clear()
    monkeypatch.setattr(closure, "_generate_melee", generate)
    monkeypatch.setattr(closure, "validate_current_melee", lambda *_: None)
    plan = {"week": "2026-W41", "mtgo_formats": [], "melee": [{"format": "modern", "event_id": "434455", "steps": []}]}
    result = workflow.stage_data(tmp_path, plan)
    assert calls == [("modern", {"434455", "471573"})]
    assert {m["event_id"] for m in result["melee_scope"]} == {"434455", "471573"}
    resumed = workflow.stage_data(tmp_path, plan, tmp_path, result)
    assert len(calls) == 1
    assert resumed["reused_melee"] == result["melee_completed"]
    changed = tmp_path / "my_archetypes/modern.yaml"
    changed.parent.mkdir()
    changed.write_text("changed rules", encoding="utf-8")
    # Legal rule edits are evaluated by current producer and consumer checks.
    workflow.stage_data(tmp_path, plan, tmp_path, result)
    assert len(calls) == 1


def test_full_melee_plan_reuses_its_checkpoints_after_later_mtgo_failure(tmp_path, monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from mtgmeta import classifier_closure as closure
    from mtgmeta.melee import classification, opportunities, stats, matchup, publish
    from mtgmeta.mtgo import publication
    monkeypatch.setattr(workflow, "require_private_output", lambda *_: None)
    monkeypatch.setattr(publication, "resolve_scope", lambda *_: SimpleNamespace(week=date(2026, 10, 5)))
    monkeypatch.setattr("mtgmeta.mana_identity.require_rule_mana_identities", lambda *_: None)
    member = {"format": "modern", "event_id": "434455",
              "steps": ["classification", "opportunities", "stats", "matchup", "publish"]}
    stale = [member]
    workflow.write(tmp_path / "stats/modern/melee/index.json", {"events": [{"event_id": "434455"}]})
    monkeypatch.setattr(closure, "current_melee_sync", lambda *_: list(stale))
    monkeypatch.setattr(closure, "validate_current_melee", lambda *_: None)
    monkeypatch.setattr(closure, "_protected_input_fingerprints", lambda *_: {"retained-source": "unchanged"})
    generated, reused = [], []
    def generate(root, format_id, *, event_ids):
        checkpoint = root.with_name(root.name + f".melee-{format_id}.progress.json")
        (reused if checkpoint.is_file() else generated).append(event_ids)
        checkpoint.write_text("{}")
        stale.clear()
    monkeypatch.setattr(closure, "_generate_melee", generate)
    def unexpected_replay(*_):
        raise AssertionError("Completed Melee producers must continue their existing checkpoints")
    for module in (classification, opportunities, stats, matchup, publish):
        monkeypatch.setattr(module, "main", unexpected_replay)
    attempts = []
    def stage(*args, **kwargs):
        attempts.append(True)
        if len(attempts) == 1:
            raise ValueError("catalog missing rendered mana")
        return {"stage": str(tmp_path / "staged")}
    monkeypatch.setattr(publication, "stage_publications", stage)
    plan = {"week": "2026-W41", "mtgo_formats": ["modern"], "melee": [member]}
    with pytest.raises(ValueError, match="catalog missing rendered mana"):
        workflow.stage_data(tmp_path, plan)
    result = workflow.stage_data(tmp_path, plan)
    assert generated == [{"434455"}] and reused == [{"434455"}]
    assert result["melee_completed"][0]["producer"] == "melee_checkpoint_continuation"


def test_failed_generation_is_discoverable_and_resumes_without_an_output_record(tmp_path, monkeypatch):
    from types import SimpleNamespace
    root = tmp_path / "candidate"
    root.mkdir()
    plan = tmp_path / "plan.json"
    plan.write_text('{"week":"2026-W41","mtgo_formats":["modern"]}')
    output = tmp_path / "result.json"
    calls = []
    def generate(*args):
        calls.append(args)
        if len(calls) == 1:
            raise OSError("third producer interrupted")
        return {"stage": str(root)}
    monkeypatch.setattr(workflow, "stage_data", generate)
    monkeypatch.setattr(workflow.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="a" * 40))
    with pytest.raises(OSError):
        workflow.stage_data_record(root, plan, output)
    found = workflow.find_delivery(tmp_path)["records"]
    assert len(found) == 1 and found[0]["state"] == "repair_required"
    assert not output.exists()
    assert workflow.main(["continue-delivery", "--record", found[0]["record"]]) == 0
    found = workflow.find_delivery(tmp_path)["records"]
    assert len(found) == 1 and found[0]["kind"] == "reviewed_data"
    original = __import__("pathlib").Path(found[0]["record"]).read_bytes()
    assert workflow.main(["continue-delivery", "--record", str(output.with_suffix(".generation.json"))]) == 0
    assert len(calls) == 2 and __import__("pathlib").Path(found[0]["record"]).read_bytes() == original
    workflow.stage_data_record(root, plan, output)
    assert len(calls) == 2
    plan.write_text('{"week":"2026-W42","mtgo_formats":["modern"]}')
    with pytest.raises(ValueError, match="different inputs"):
        workflow.stage_data_record(root, plan, output)


@pytest.mark.parametrize("change", [None, "page", "reference", "started", "duplicate"])
def test_combined_content_reuses_decisions_without_generation(tmp_path, monkeypatch, change):
    from tools.delivery import weekly
    site = tmp_path / "site"
    site.mkdir()
    packets, paths = {}, []
    for fmt in ("standard", "modern"):
        packet = submissions.make_packet("preview", fmt, "2026-W41", {"final_page": {"copy": fmt}}, bindings={})
        packets[fmt] = packet
        receipt = submissions.record_decision(packet, None, ["final_page"], evidence="synthetic-owner",
            accepted_on="2026-10-10", entrypoint="http://localhost/test")
        accepted = tmp_path / (fmt + ".accepted.json")
        workflow.write(accepted, {"submission": packet, "decisions": receipt})
        path = tmp_path / (fmt + ".delivery.json")
        weekly.create_record(path, kind="landing_content", root=tmp_path, site=site,
            scope={"week": "2026-W41", "mtgo_formats": [fmt]}, references=[accepted], source="fixed")
        paths.append(path)
    monkeypatch.setattr(submissions, "preview_packet", lambda root, fmt: packets[fmt])
    if change == "page":
        packets["modern"] = submissions.make_packet("preview", "modern", "2026-W41", {"final_page": {"copy": "changed"}}, bindings={})
    elif change == "reference":
        workflow.write(tmp_path / "modern.accepted.json", {})
    elif change == "started":
        record = weekly.read(paths[0])
        record["progress"]["base"] = None
        weekly.save(paths[0], record)
    elif change == "duplicate":
        paths.append(paths[0])
    originals = [p.read_bytes() for p in paths]
    output = tmp_path / "batch.delivery.json"
    if change:
        with pytest.raises(ValueError):
            workflow.combine_content_records(tmp_path, site, paths, output)
        assert not output.exists()
    else:
        result = workflow.combine_content_records(tmp_path, site, paths, output)
        assert result["formats"] == ["standard", "modern"]
        assert len(weekly.read(output)["identity"]["references"]) == 2
    assert [p.read_bytes() for p in paths] == originals
