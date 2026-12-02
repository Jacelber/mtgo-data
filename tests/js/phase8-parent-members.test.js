"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const matchup = require("../../assets/js/phase8/matchup-model.js");
const context = vm.createContext({ArchetypeVisuals: {manaIdentities: {}}, state: {statsExpanded: new Set(), tabletopExpanded: new Set(), tabletopDirection: "desc"}});
for (const name of ["app-mtgo.js", "app-tabletop.js"]) {
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../../assets/js/phase8", name), "utf8"), context);
}

test("direct parent members keep the parent identity while its real child stays expandable", () => {
  const parent = {id: "elves", count: 3, direct_members: {count: 1}, subtypes: [{id: "golgari", count: 2}]};
  const group = context.statisticsGroups([parent])[0];
  assert.equal(group.directId, "elves");
  assert.equal(group.expandable, true);
  assert.equal(context.compositionAction(parent).kind, "subtypes");
  const tabletop = {archetype_id: "elves", deck_count: 3, direct_members: {deck_count: 1}, subtypes: [{subtype_id: "golgari", deck_count: 2}]};
  const tableGroup = context.tabletopGroups({archetypes: [tabletop]})[0];
  assert.equal(tableGroup.directIdentity, "elves");
  assert.equal(tableGroup.expandable, true);
  // Existing singleton-child behavior remains valid when no parent members exist.
  parent.direct_members.count = 0; tabletop.direct_members.deck_count = 0;
  assert.equal(context.statisticsGroups([parent])[0].directId, "elves/golgari");
  assert.equal(context.statisticsGroups([parent])[0].expandable, false);
  assert.equal(context.tabletopGroups({archetypes: [tabletop]})[0].directIdentity, "elves/golgari");
});

test("parent matchup totals include direct members without adding a fictitious color child", () => {
  const document = {hierarchical: true, parent_order: ["elves", "other"], min_sample_hint: 20,
    hierarchy: {parents: [
      {id: "elves", name: "Elves", subtype_ids: ["elves/golgari"], expandable: true},
      {id: "other", name: "Other", subtype_ids: [], expandable: false},
    ], leaves: [
      {id: "elves", kind: "archetype", parent_id: "elves", display_name: "Elves"},
      {id: "elves/golgari", kind: "subtype", parent_id: "elves", display_name: "Golgari Elves"},
      {id: "other", kind: "archetype", parent_id: "other", display_name: "Other"},
    ]}, leaf_matrix: {
      elves: {other: {wins: 1, losses: 0, draws: 0}},
      "elves/golgari": {other: {wins: 0, losses: 2, draws: 0}},
      other: {elves: {wins: 0, losses: 1, draws: 0}, "elves/golgari": {wins: 2, losses: 0, draws: 0}},
    }};
  const active = matchup.activeMatchupDocument(document, 20);
  assert.equal(active.hierarchy.parents[0].expandable, true);
  const view = matchup.buildView(active, ["elves"], []);
  assert.deepEqual(view.rows.map(row => row.id), ["elves", "elves/golgari", "other"]);
  assert.equal(view.matrix.elves.other.wins, 1);
  assert.equal(view.matrix.elves.other.losses, 2);
  assert.equal(view.matrix.elves.other.matches, 3);
  assert.equal(view.matrix["elves/golgari"].other.matches, 2);
});
