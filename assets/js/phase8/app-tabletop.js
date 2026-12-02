"use strict";

function scopeLabel(scope, formatId) {
  return I18n.tabletopScopeLabel(scope, formatId);
}

function eventDateRange(date) {
  if (!date) return "—";
  if (typeof date === "string") return date;
  return date.start === date.end ? date.start : `${date.start} ～ ${date.end}`;
}

function eventStructureLabel(value) {
  const key = {
    mixed: "tabletop.structure.mixed",
    constructed_day2: "tabletop.structure.constructed_day2",
    constructed_single_stage: "tabletop.structure.constructed_single_stage",
  }[value];
  return key ? t(key) : value;
}

function qualityStatusLabel(value) {
  const key = {
    ok: "tabletop.quality.ok",
    warning: "tabletop.quality.warning",
    blocked: "tabletop.quality.blocked",
  }[value];
  return key ? t(key) : value;
}

function issueMessage(issue, formatId) {
  const key = {
    unknown_classifications: "tabletop.issue.unknown",
    no_sideboard_unknown: "tabletop.issue.no_sideboard",
    missing_or_unavailable_decklists: "tabletop.issue.unavailable_decklists",
    disqualified_participant_matches_excluded: "tabletop.issue.disqualified",
    mixed_event_day2_selection_bias: "tabletop.day2_bias",
    overall_standings_include_non_constructed_results: "tabletop.issue.overall_standings",
  }[issue.code];
  return key ? t(key, {
    count: issue.count,
    format: formatLabel(formatId),
  }) : issue.message;
}

function overviewRecord(record) {
  return record?.literal_record || record;
}

function eventDeckMatchesIdentity(deck, identityId) {
  const [archetypeId, subtypeId] = identityId.split("/");
  return deck.classification?.archetype_id === archetypeId
    && (!subtypeId || deck.classification?.subtype_id === subtypeId);
}

function bestEventDeck(identityId, scopeId) {
  const candidates = (currentContext.tabletopDecks?.decks || []).filter(deck => {
    const scope = deck.scopes?.[scopeId];
    return eventDeckMatchesIdentity(deck, identityId)
      && deck.participant_status !== "disqualified"
      && !deck.statistics_eligibility?.played_match_metrics_excluded
      && deck.decklist?.status === "submitted"
      && deck.decklist?.cards?.length
      && scope?.participated;
  });
  candidates.sort((left, right) => {
    const a = left.scopes[scopeId];
    const b = right.scopes[scopeId];
    return (b.average_points_per_effective_round ?? -1) - (a.average_points_per_effective_round ?? -1)
      || (b.constructed_points ?? -1) - (a.constructed_points ?? -1)
      || (b.played_record?.wins ?? -1) - (a.played_record?.wins ?? -1)
      || String(left.participant_id).localeCompare(String(right.participant_id));
  });
  return candidates[0] || null;
}

function eventDeckForDisplay(deck) {
  if (!deck) return null;
  const cards = deck.decklist.cards || [];
  return {
    player: deck.player_name,
    final_rank: deck.final_rank,
    main_deck: cards.filter(card => card.section === "main").map(card => ({ name: card.name, qty: card.quantity })),
    side_deck: cards.filter(card => card.section === "sideboard").map(card => ({ name: card.name, qty: card.quantity })),
  };
}

function tabletopDetailRow(identityId, columnCount) {
  return `<tr class="deck-detail-row"><td colspan="${columnCount}">${tabletopDeckDetail(identityId, {
    responsiveKey: `tabletop-detail:${identityId}`,
  })}</td></tr>`;
}

function tabletopDeckDetail(identityId, options = {}) {
  const source = bestEventDeck(identityId, state.tabletopScope);
  const exactDeck = eventDeckForDisplay(source);
  const mtgoBase = locateDeck(currentContext.mtgoDecks, identityId);
  const performance = source?.scopes?.[state.tabletopScope];
  const record = performance?.played_record;
  const title = classifierIdentityName(identityId);
  const performanceHtml = performance ? `<div class="event-deck-performance">
    <strong>${t("tabletop.scope_performance", {
      scope: scopeLabel(state.tabletopScope, currentContext.eventFormat),
    })}</strong>
    <span>${t("tabletop.performance_summary", {
      average: number(performance.average_points_per_effective_round),
      points: performance.constructed_points,
      record: record ? `${record.wins}-${record.losses}-${record.draws}` : t("tabletop.no_valid_matches"),
    })}</span>
    <small>${t("tabletop.selection_rule")}</small>
  </div>` : "";
  return deckDetailHtml({
    title,
    exactDeck,
    exactDeckTitle: t("tabletop.best_deck"),
    averageDeck: mtgoBase?.average_deck,
    comparison: { date: eventDateRange(currentContext.overview.event.date) },
    closeAction: "data-close-tabletop-detail",
    referenceNote: t("tabletop.mtgo_reference"),
    performanceHtml,
    showDeviation: false,
    ...options,
  });
}

function tabletopOverall(scope, playedRecords) {
  if (!scope.literal_record && !playedRecords) {
    throw new Error("Overview has no overall record or legacy participant records");
  }
  const counts = (playedRecords || []).reduce((total, record) => {
    total.wins += record.wins;
    total.losses += record.losses;
    total.draws += record.draws;
    return total;
  }, { wins: 0, losses: 0, draws: 0 });
  const record = scope.literal_record || ReviewData.literalRecord(counts);
  const completedRounds = [
    "played_win", "played_loss", "played_draw", "intentional_draw", "bye", "awarded_win_top8_lock",
  ].reduce((total, result) => total + (scope.result_counts[result] || 0), 0);
  const completion = scope.theoretical_rounds
    ? completedRounds / scope.theoretical_rounds
    : null;
  return {
    name: t("tabletop.overall"),
    overall: true,
    deck_count: scope.participant_count,
    metagame_share: 1,
    average_points_per_effective_round: scope.average_points_per_effective_round,
    completion_rate: completion,
    day2_conversion: scope.day2_conversion,
    high_score: scope.high_score_deck_count === null ? null : { count: scope.high_score_deck_count },
    literal_record: record,
    subtypes: [],
  };
}

function tabletopRow(record, className = "", advancementMetric = "high_score") {
  const match = record.literal_record || overviewRecord(record.match_record?.all_matches);
  const advancementCell = advancementMetric
    ? `<td class="number">${advancementMetric === "day2_conversion"
      ? pct(record.day2_conversion)
      : (record.high_score?.count ?? "—")}</td>`
    : "";
  return `<tr class="${className}">
    <td class="identity-cell">${record.nameHtml || escapeHtml(record.display_name || record.archetype_name || record.name)}</td>
    <td class="number">${record.deck_count}</td><td class="number">${pct(record.metagame_share)}</td>
    <td class="number">${number(record.average_points_per_effective_round)}</td>
    <td class="number">${pct(match?.win_rate)}</td>
    <td class="number">${match ? `${match.wins}-${match.losses}-${match.draws}` : "—"}</td>
    <td class="number">${match?.matches ?? "—"}</td><td class="number">${pct(record.completion_rate)}</td>
    ${advancementCell}
  </tr>`;
}

function tabletopParentIdentity(record) {
  if (
    record?.group_id === "unknown"
    && record?.classification_status === "unknown"
    && record?.archetype_id === null
  ) return "unknown";
  return record?.archetype_id;
}

function tabletopSortValue(record, key) {
  if (key === "name") {
    return classifierName(tabletopParentIdentity(record), record.subtype_id).toLowerCase();
  }
  if (key === "win_rate") return overviewRecord(record.match_record?.all_matches)?.win_rate ?? -1;
  if (key === "matches") return overviewRecord(record.match_record?.all_matches)?.matches ?? -1;
  if (key === "day2_conversion") return record.day2_conversion ?? -1;
  if (key === "high_score") return record.high_score?.count ?? -1;
  return record[key] ?? -1;
}

function sortedTabletopArchetypes(archetypes) {
  const direction = state.tabletopDirection === "asc" ? 1 : -1;
  return [...archetypes].sort((left, right) => {
    const a = tabletopSortValue(left, state.tabletopSort);
    const b = tabletopSortValue(right, state.tabletopSort);
    return a < b ? -direction : a > b ? direction : 0;
  });
}

function activeTabletopSubtypes(parent) {
  return (parent.subtypes || []).filter(subtype => Number(subtype.deck_count) > 0);
}

function tabletopExpandable(parent) {
  const count = activeTabletopSubtypes(parent).length;
  return count >= 2 || (count > 0 && Number(parent.direct_members?.deck_count) > 0);
}

function tabletopGroups(scope) {
  return sortedTabletopArchetypes(scope.archetypes).map(parent => {
    const subtypes = activeTabletopSubtypes(parent);
    const expandable = tabletopExpandable(parent);
    const open = expandable && state.tabletopExpanded.has(parent.archetype_id);
    const directIdentity = subtypes.length === 1 && !parent.direct_members?.deck_count
      ? `${parent.archetype_id}/${subtypes[0].subtype_id}`
      : parent.archetype_id;
    return { parent, subtypes, expandable, open, directIdentity };
  });
}

function tabletopOverview(scope, presentation) {
  const advancementMetric = presentation.advancement_metric;
  const columnCount = advancementMetric ? 9 : 8;
  const overall = tabletopOverall(scope, currentContext.tabletopDecks?.decks.map(
    deck => deck.scopes[state.tabletopScope].played_record,
  ));
  const identityNames = new Map();
  scope.archetypes.forEach(parent => {
    if (parent.archetype_id) {
      identityNames.set(parent.archetype_id, classifierName(parent.archetype_id));
    }
    activeTabletopSubtypes(parent).forEach(subtype => {
      identityNames.set(
        `${parent.archetype_id}/${subtype.subtype_id}`,
        classifierName(parent.archetype_id, subtype.subtype_id)
      );
    });
  });
  currentContext.tabletopIdentityNames = identityNames;
  const groups = tabletopGroups(scope);
  const rows = groups.map(({ parent, subtypes, expandable, open, directIdentity }) => {
    const nameHtml = expandable
      ? `<button class="name-button hierarchy-toggle" type="button" data-tabletop-toggle="${escapeHtml(parent.archetype_id)}"
          data-responsive-key="tabletop-action:${escapeHtml(parent.archetype_id)}" aria-expanded="${open}">
          <span class="round-toggle">${open ? "−" : "+"}</span>${manaIdentityHtml(directIdentity || parent.archetype_id)}<span class="identity-label">${escapeHtml(classifierName(parent.archetype_id))}</span></button>`
      : directIdentity
        ? `<button class="name-button" type="button" data-tabletop-detail="${escapeHtml(directIdentity)}"
            data-responsive-key="tabletop-action:${escapeHtml(directIdentity)}"
            aria-expanded="${state.tabletopDetailIdentity === directIdentity}">
            ${manaIdentityHtml(directIdentity || parent.archetype_id)}<span class="identity-label">${escapeHtml(classifierName(parent.archetype_id))}</span></button>`
        : `<span class="identity-label">${escapeHtml(classifierName(tabletopParentIdentity(parent)))}</span>`;
    const parentDetail = expandable && parent.direct_members?.deck_count
      ? `<button class="name-button" type="button" data-tabletop-detail="${escapeHtml(parent.archetype_id)}"
          aria-expanded="${state.tabletopDetailIdentity === parent.archetype_id}">${t("mobile.view_deck")}</button>`
      : "";
    const output = [tabletopRow({ ...parent, nameHtml: nameHtml + parentDetail }, "", advancementMetric)];
    if ((!expandable || parent.direct_members?.deck_count) && directIdentity && state.tabletopDetailIdentity === directIdentity) {
      output.push(tabletopDetailRow(directIdentity, columnCount));
    }
    if (open) {
      subtypes.forEach(subtype => {
        const identityId = `${parent.archetype_id}/${subtype.subtype_id}`;
        output.push(tabletopRow({
          ...subtype,
          literal_record: overviewRecord(subtype.match_record?.all_matches),
          nameHtml: `<button class="name-button" type="button" data-tabletop-detail="${escapeHtml(identityId)}"
            data-responsive-key="tabletop-action:${escapeHtml(identityId)}"
            aria-expanded="${state.tabletopDetailIdentity === identityId}">
            ${manaIdentityHtml(identityId)}<span class="identity-label">${escapeHtml(classifierName(
              parent.archetype_id,
              subtype.subtype_id
            ))}</span></button>`,
        }, "subtype-row", advancementMetric));
        if (state.tabletopDetailIdentity === identityId) {
          output.push(tabletopDetailRow(identityId, columnCount));
        }
      });
    }
    return output.join("");
  }).join("");
  const sortHeader = (label, key, tip) => {
    const arrow = state.tabletopSort === key ? (state.tabletopDirection === "desc" ? "▼" : "▲") : "";
    const accessories = `${arrow ? `<span class="sort-indicator" aria-hidden="true">${arrow}</span>` : ""}${tip ? infoTip(tip) : ""}`;
    return `<button class="sort-button" type="button" data-tabletop-sort="${key}"
      data-responsive-key="tabletop-sort-field:${escapeHtml(key)}">
      <span class="sort-label">${label}</span></button>${accessories ? `<span class="sort-accessories">${accessories}</span>` : ""}`;
  };
  const advancementHeader = advancementMetric
    ? advancementMetric === "day2_conversion"
      ? sortHeader(
        t("tabletop.day2_conversion"),
        "day2_conversion",
        t("tabletop.day2_conversion_tip")
      )
      : sortHeader(t("tabletop.high_score_decks"), "high_score")
    : "";
  const sortOptions = [
    ["name", t("tabletop.deck_type")],
    ["deck_count", t("tabletop.deck_count")],
    ["metagame_share", t("tabletop.metagame_share")],
    ["average_points_per_effective_round", t("tabletop.average_points")],
    ["win_rate", t("tabletop.win_rate")],
    ["matches", t("tabletop.valid_matches")],
    ["completion_rate", t("tabletop.completion_rate")],
    ...(advancementMetric
      ? [advancementMetric === "day2_conversion"
        ? ["day2_conversion", t("tabletop.day2_conversion")]
        : ["high_score", t("tabletop.high_score_decks")]]
      : []),
  ].map(([key, label]) => ({ key, label }));
  return `<div class="panel-toolbar"><h2>${t("tabletop.overview_title")}</h2>
      <button id="tabletop-expand-all" class="secondary-button" type="button">${state.tabletopExpanded.size ? t("stats.hide_subtypes") : t("stats.show_subtypes")}</button>
    </div><div class="desktop-metric-table table-scroll"><table class="data-table metric-columns" style="width:${advancementMetric ? 1250 : 1125}px;min-width:100%">
      ${fixedColumns(columnCount)}<thead><tr><th>${sortHeader(t("tabletop.deck_type"), "name")}</th><th class="number">${sortHeader(t("tabletop.deck_count"), "deck_count")}</th>
        <th class="number">${sortHeader(t("tabletop.metagame_share"), "metagame_share")}</th>
        <th class="number">${sortHeader(t("tabletop.average_points"), "average_points_per_effective_round", t("tabletop.average_points_tip"))}</th>
        <th class="number">${sortHeader(t("tabletop.win_rate"), "win_rate", t("tabletop.win_rate_tip"))}</th><th class="number">${t("tabletop.record")}</th>
        <th class="number">${sortHeader(t("tabletop.valid_matches"), "matches", t("tabletop.valid_matches_tip"))}</th>
        <th class="number">${sortHeader(t("tabletop.completion_rate"), "completion_rate", t("tabletop.completion_rate_tip"))}</th>
        ${advancementMetric ? `<th class="number">${advancementHeader}</th>` : ""}</tr></thead>
      <tbody>${tabletopRow(overall, "overall-row", advancementMetric)}${rows}</tbody>
    </table></div>
    <div class="mobile-metric-layout">
      ${mobileSortControls({
        kind: "tabletop",
        current: state.tabletopSort,
        direction: state.tabletopDirection,
        options: sortOptions,
      })}
      ${tabletopCards(groups, overall, advancementMetric)}
    </div>`;
}

function tabletopMatchup(matchupDocument, scopeId, eventFormat, overviewScope) {
  const scope = matchupDocument.scopes[scopeId];
  const activeDocument = ReviewData.activeMatchupDocument({
    hierarchical: true,
    hierarchy: matchupDocument.hierarchy,
    parent_order: scope.parent_order,
    leaf_matrix: scope.leaf_matrix,
  }, LOW_SAMPLE_THRESHOLD);
  const viewDocument = localizedMatchupDocument({
    ...activeDocument,
    parent_order: ReviewData.orderParentIdsByMatches(activeDocument),
  });
  const mainstreamParentIds = state.matchupMainstreamOnly
    ? ReviewData.mainstreamParentIds(
      overviewScope?.archetypes,
      "archetype_id",
      "metagame_share"
    )
    : null;
  const mainstreamUnavailable = state.matchupMainstreamOnly
    && mainstreamParentIds === null;
  currentContext.matchupDisplayDocument = viewDocument;
  currentContext.matchupMainstreamParentIds = mainstreamParentIds;
  currentContext.matchupMainstreamUnavailable = mainstreamUnavailable;
  synchronizeMatchupFilter(viewDocument);
  return `<div class="panel-toolbar"><div><h2>${t("tabletop.matchup_title")}</h2>
      <p class="matrix-toolbar-note">${t("tabletop.matchup_note", {
        scope: scopeLabel(scopeId, eventFormat),
        count: scope.included_match_count,
      })}</p></div>
      <button id="matchup-expand-all" class="secondary-button" type="button">${state.matchupRows.size || state.matchupColumns.size ? t("matchup.collapse_all") : t("matchup.expand_all")}</button>
    </div>${matchupViewControls(viewDocument, "tabletop", mainstreamUnavailable)}${matchupLegend(viewDocument.min_sample_hint)}${matchupProjection(viewDocument)}`;
}

function tabletopMultiEventMatchup(matchupDocument, eventFormat) {
  const activeDocument = ReviewData.activeMatchupDocument({
    hierarchical: true,
    hierarchy: matchupDocument.hierarchy,
    parent_order: matchupDocument.parent_order,
    leaf_matrix: matchupDocument.leaf_matrix,
  }, matchupDocument.rate_method.low_sample_threshold);
  const viewDocument = localizedMatchupDocument({
    ...activeDocument,
    parent_order: ReviewData.orderParentIdsByMatches(activeDocument),
  });
  currentContext.matchupDisplayDocument = viewDocument;
  currentContext.matchupMainstreamParentIds = null;
  currentContext.matchupMainstreamUnavailable = true;
  synchronizeMatchupFilter(viewDocument);
  const includedEvents = matchupDocument.event_ids.map((eventId, index) => (
    `<li>${t("tabletop.multi_event_identity", {
      name: escapeHtml(matchupDocument.event_names[index]),
      id: escapeHtml(eventId),
    })}</li>`
  )).join("");
  return `<div class="panel-toolbar"><div><h2>${t("tabletop.matchup_title")}</h2>
      <p class="matrix-toolbar-note">${t("tabletop.multi_matchup_note", {
        scope: scopeLabel(matchupDocument.scope, eventFormat),
        events: matchupDocument.event_ids.length,
        count: matchupDocument.included_match_count,
      })}</p></div>
      <button id="matchup-expand-all" class="secondary-button" type="button">${state.matchupRows.size || state.matchupColumns.size ? t("matchup.collapse_all") : t("matchup.expand_all")}</button>
    </div>
    <div class="multi-event-summary" aria-label="${escapeHtml(t("tabletop.multi_included_events"))}">
      <strong>${t("tabletop.multi_included_events")}</strong>
      <ul class="quality-list">${includedEvents}</ul>
      <p>${t("tabletop.multi_overview_separate")}</p>
      <div class="quality-notice"><strong>${t("tabletop.data_quality")}</strong>
        <ul class="quality-list"><li>${t("tabletop.statistics_scope")}</li></ul></div>
    </div>
    <div class="matchup-view-controls">${matchupFilterControls(viewDocument)}</div>
    ${matchupLegend(viewDocument.min_sample_hint)}${matchupProjection(viewDocument)}`;
}

async function tabletopView(request) {
  const { target } = request;
  const indexPath = target.path;
  const requestedEventIds = target.tabletopView === "matchup"
    ? [...target.tabletopSelectedEvents]
    : [target.tabletopEventId].filter(Boolean);
  const requestedActiveEventId = target.tabletopEventId;
  const {
    eventFormat,
    eventEntry,
    index,
    matchup,
    meta,
    mtgoDecks,
    overview,
    quality,
    selectedEventEntries,
    tabletopDecks,
  } = await TabletopController.loadEvent(
    indexPath,
    target.tabletopEventId,
    target.format,
    MtgoController,
    {
      includeMatchup: target.tabletopView === "matchup",
      includeDecks: target.tabletopView === "overview" && Boolean(target.tabletopDetailIdentity),
      requireOverall: target.tabletopView === "overview",
      retain: request.retain,
      includeComparisonDecks: target.tabletopView === "overview"
        && Boolean(target.tabletopDetailIdentity),
      selectedEventIds: requestedEventIds,
    }
  );
  if (!request.isCurrent()) return null;
  const canonicalIdentityOrder = [
    ...request.contract.names.keys(),
    "unknown",
  ];
  const multiEventMatchup = selectedEventEntries.length > 1
    ? (await TabletopController.loadMultiEventMatchups(
        indexPath,
        index,
        selectedEventEntries,
        target.format,
        canonicalIdentityOrder,
        request.retain
      )).multiEventMatchup
    : null;
  return request.commit(() => {
    state.tabletopEventId = eventEntry.event_id;
    const admittedSelectedEventIds = selectedEventEntries.map(item => item.event_id);
    if (state.tabletopView === "matchup") {
      state.tabletopSelectedEvents = new Set(admittedSelectedEventIds);
    } else {
      const catalogEventIds = new Set(index.events.map(item => item.event_id));
      state.tabletopSelectedEvents = new Set(
        [...state.tabletopSelectedEvents].filter(eventId => catalogEventIds.has(eventId))
      );
      if (!state.tabletopSelectedEvents.size) {
        state.tabletopSelectedEvents.add(eventEntry.event_id);
      }
    }
    const normalizedRequestedEventIds = [...new Set(requestedEventIds)]
      .sort((left, right) => left.length - right.length || left.localeCompare(right));
    if (
      normalizedRequestedEventIds.join(",")
        !== admittedSelectedEventIds.join(",")
      || requestedActiveEventId !== state.tabletopEventId
    ) {
      queueUrlWrite("replace");
    }
    if (!state.tabletopLastSelectedEventId) {
      state.tabletopLastSelectedEventId = eventEntry.event_id;
    }
    const selectedEventIds = state.tabletopView === "matchup"
      ? selectedEventEntries.map(item => item.event_id)
      : [eventEntry.event_id];
    const scopeState = TabletopController.resolveScopeState({
      events: index.events,
      selectedEventIds,
      activeEventId: eventEntry.event_id,
      requestedScope: state.tabletopScope,
      preferredSingleScope: state.tabletopLastScopeByEvent.get(eventEntry.event_id),
      restoreSingleScope: state.tabletopWasMultiEvent && selectedEventIds.length === 1,
    });
    state.tabletopScope = scopeState.scope;
    if (!scopeState.multi_event) {
      state.tabletopLastScopeByEvent.set(eventEntry.event_id, state.tabletopScope);
    }
    state.tabletopWasMultiEvent = scopeState.multi_event;
    const scope = overview.scopes[state.tabletopScope];
    const expandableIds = new Set(scope.archetypes.filter(tabletopExpandable).map(parent => parent.archetype_id));
    state.tabletopExpanded = new Set([...state.tabletopExpanded].filter(id => expandableIds.has(id)));
    const detailIdentities = new Set();
    scope.archetypes.forEach(parent => {
      const subtypes = activeTabletopSubtypes(parent);
      if (parent.direct_members?.deck_count) detailIdentities.add(parent.archetype_id);
      if (subtypes.length === 1) {
        detailIdentities.add(`${parent.archetype_id}/${subtypes[0].subtype_id}`);
      } else if (subtypes.length >= 2) {
        subtypes.forEach(subtype => {
          detailIdentities.add(`${parent.archetype_id}/${subtype.subtype_id}`);
        });
      } else if (parent.archetype_id) detailIdentities.add(parent.archetype_id);
    });
    if (
      state.tabletopDetailIdentity
      && !detailIdentities.has(state.tabletopDetailIdentity)
    ) {
      state.tabletopDetailIdentity = null;
    }
    const presentation = TabletopController.structurePresentation(
      overview,
      state.tabletopScope
    );
    const overviewScope = presentation.advancement_metric === "day2_conversion"
      && state.tabletopScope === "all_constructed"
      ? TabletopController.withDay2Conversion(scope, overview.scopes.day2)
      : scope;
    const allowedSortKeys = new Set([
      "name",
      "deck_count",
      "metagame_share",
      "average_points_per_effective_round",
      "win_rate",
      "matches",
      "completion_rate",
      presentation.advancement_metric,
    ]);
    if (!allowedSortKeys.has(state.tabletopSort)) {
      state.tabletopSort = "deck_count";
      state.tabletopDirection = "desc";
      queueUrlWrite("replace");
    }
    currentContext = {
      tabletopIndex: index,
      eventFormat,
      eventEntry,
      meta,
      overview,
      matchup,
      quality,
      canonicalIdentityOrder,
      multiEventMatchup,
      selectedEventEntries,
      tabletopDecks,
      mtgoDecks,
      scopeState,
    };
    const viewTabs = `<div class="tabletop-view-tabs subview-tabs" role="group" aria-label="${t("tabletop.view_label")}">
      <button type="button" data-tabletop-view="overview" class="${state.tabletopView === "overview" ? "active" : ""}">${t("tabletop.overview")}</button>
      <button type="button" data-tabletop-view="matchup" class="${state.tabletopView === "matchup" ? "active" : ""}">${t("tabletop.matchups")}</button>
    </div>`;
    const selector = state.tabletopView === "overview"
      ? `<div class="select-row"><label for="tabletop-event">${t("tabletop.select_event")}</label><select id="tabletop-event">${index.events.map(item => (
          `<option value="${escapeHtml(item.event_id)}" ${item.event_id === state.tabletopEventId ? "selected" : ""}>${escapeHtml(item.name)}</option>`
        )).join("")}</select></div>`
      : `<div class="select-row"><span>${t("tabletop.select_event")}</span><div class="event-selector-pane">${index.events.map(item => (
          `<label><input type="checkbox" data-tabletop-event-check="${escapeHtml(item.event_id)}"
            ${state.tabletopSelectedEvents.has(item.event_id) ? "checked" : ""}> ${escapeHtml(item.name)}</label>`
        )).join("")}</div></div>`;
    const disabledScopes = new Set(scopeState.disabled_scopes);
    const scopes = `<div class="range-buttons" aria-label="${t("tabletop.event_scope")}">${scopeState.scope_order.map(scopeId => (
      `<button type="button" data-tabletop-scope="${scopeId}" class="${state.tabletopScope === scopeId ? "active" : ""}"
        ${disabledScopes.has(scopeId) ? 'disabled aria-disabled="true"' : ""}>${scopeLabel(scopeId, eventFormat)}</button>`
    )).join("")}</div>`;
    const scopeLock = scopeState.multi_event
      ? `<p class="scope-lock-note">${t("tabletop.multi_scope_lock")}</p>`
      : "";
    const freshness = tabletopFreshness(
      scopeState, selectedEventIds, overview, scope, quality
    );
    const retainedQualityCodes = new Set([
      "disqualified_participant_matches_excluded",
      "missing_or_unavailable_decklists",
      "unknown_classifications",
      "no_sideboard_unknown",
    ]);
    if (presentation.show_mixed_selection_bias) {
      retainedQualityCodes.add("mixed_event_day2_selection_bias");
    }
    const issueList = quality.issues.filter(issue => retainedQualityCodes.has(issue.code)).map(issue => (
      issue.code === "disqualified_participant_matches_excluded"
        ? `<li>${t("tabletop.disqualified", {
          participants: quality.counts.disqualified_participant_count,
          matches: quality.counts.disqualified_matches_excluded,
        })}</li>`
        : `<li>${escapeHtml(issueMessage(issue, eventFormat))}</li>`
    )).join("");
    const qualityNotice = `<div class="quality-notice"><strong>${t("tabletop.data_quality")}</strong>
      <ul class="quality-list"><li>${t("tabletop.statistics_scope")}</li>${issueList}</ul></div>`;
    const eventSummary = scopeState.multi_event ? "" : `
      <section class="panel event-summary" aria-label="${escapeHtml(overview.event.name)}"><div class="event-title-row"><strong>${escapeHtml(overview.event.name)}</strong>
        <a href="${escapeHtml(overview.event.source_url)}" target="_blank" rel="noopener">${t("tabletop.source_event")}</a></div>
        <p>${escapeHtml(eventStructureLabel(overview.event_structure))} · ${t("tabletop.event_id", { id: escapeHtml(overview.event_id) })}</p>
        ${qualityNotice}
      </section>`;
    const content = scopeState.multi_event
      ? tabletopMultiEventMatchup(multiEventMatchup, eventFormat)
      : state.tabletopView === "overview"
        ? tabletopOverview(overviewScope, presentation)
        : tabletopMatchup(matchup, state.tabletopScope, eventFormat, scope);
    return `${viewTabs}${selector}${scopes}${scopeLock}${freshness}${eventSummary}
      <section class="panel">${content}</section>`;
  });
}
