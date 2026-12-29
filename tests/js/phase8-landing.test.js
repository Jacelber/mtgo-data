"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(
  path.join(__dirname, "../../assets/js/phase8/app-mtgo.js"),
  "utf8"
);
const freshnessSource = fs.readFileSync(
  path.join(__dirname, "../../assets/js/phase8/app-freshness.js"),
  "utf8"
);

function landingFunctions(language = "zh", loadedContext = {}) {
  const context = {
    ArchetypeVisuals: { manaIdentities: {} },
    I18n: { language: () => language },
    classifierName: (parentId, subtypeId = null) => subtypeId || parentId,
    REPRESENTATIVE_CARDS: loadedContext.representativeCards || {},
    URL,
    currentContext: loadedContext,
    cardDisplay: (name, englishLocalImage = null) => {
      const chineseImage = loadedContext.localizedImages?.[name];
      const chineseLink = loadedContext.localizedLinks?.[name];
      const scryfallLink = `https://scryfall.com/search?q=${encodeURIComponent(`!"${name}"`)}`;
      if (language === "zh" && chineseImage) {
        return {
          displayName: `中-${name}`,
          image: chineseImage,
          source: "chinese-mtgch",
          linkUrl: chineseLink || scryfallLink,
          linkProvider: chineseLink ? "mtgch" : "scryfall",
        };
      }
      return {
        displayName: language === "zh" ? `中-${name}` : name,
        image: englishLocalImage || `https://api.scryfall.com/cards/named?exact=${encodeURIComponent(name)}&format=image&version=normal`,
        source: englishLocalImage ? "english-local" : "english-scryfall",
        linkUrl: language === "zh" && chineseLink ? chineseLink : scryfallLink,
        linkProvider: language === "zh" && chineseLink ? "mtgch" : "scryfall",
      };
    },
    escapeHtml: value => String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;"),
    localizedValue: value => language === "en"
      ? (value.en || value.zh || "")
      : (value.zh || value.en || ""),
    manaIdentityHtml: () => "",
    pct: value => `${(Number(value) * 100).toFixed(1)}%`,
    state: {
      compositionIdentity: null,
      classifierNameContract: loadedContext.classifierNameContract,
      detailIdentity: null,
      format: "standard",
      landingFeatureOpen: new Set(),
      product: "mtgo-landing",
    },
    t: key => key,
    deckDetailHtml: value => JSON.stringify(value),
    window: {
      addEventListener: () => {},
      location: { href: "http://localhost/index.html" },
    },
  };
  context.globalThis = context;
  vm.runInNewContext(`${freshnessSource}\n${source}
    globalThis.__landing = {
      landingFreshness,
      landingDirection,
      landingEnvironmentDetailTitle,
      landingEnvironmentName,
      landingEnvironmentRows,
      landingRepresentatives,
      landingFeatureHtml,
      landingFeatureDetail,
      landingFeatureCard,
      landingFeatureItems,
      landingSummaryText,
    };`, context);
  return context.__landing;
}

test("only the retained environment uses its previous parent label", () => {
  const landingNames = new Map([["active", { en: "Before", zh: "原合计" }]]);
  for (const lang of ["zh", "en"]) {
    const reader = landingFunctions(lang, { classifierNameContract: { landingNames } });
    const row = { archetype_id: "active", display_name: "Before" };
    assert.equal(reader.landingEnvironmentName(row), lang === "zh" ? "原合计" : "Before");
    assert.equal(reader.landingEnvironmentName({ ...row, display_name: "New" }), "active");
  }
});

test("tabletop Feature preserves event and Swiss record without an MTGO average", () => {
  const item = {destination_id: "deck:aaaaaaaaaaaaaaaaaaaa", archetype_id: "a", subtype_id: null,
    category: "new_technology", positioning: {zh: "说明", en: "Copy"}, featured_cards: [],
    deck: {source: "melee", event_id: "42", event_name: "Major <Event>", final_rank: 11,
      swiss_record: {wins: 10, losses: 2, draws: 1}, main_deck: [], side_deck: []}};
  for (const language of ["zh", "en"]) {
    const reader = landingFunctions(language, {featureDecks: {decks: {a: {archetype_id: "a", average_deck: {sample_size: 99}}}}});
    const details = JSON.parse(reader.landingFeatureDetail(item));
    assert.equal(details.exactDeck.final_rank, 11);
    assert.equal(details.showEventContext, true);
    assert.equal(details.showReference, false);
    assert.equal(details.averageDeck, undefined);
    assert.match(details.performanceHtml, /10-2-1/);
    assert.match(reader.landingFeatureHtml(item), /Major &lt;Event&gt;.*10-2-1/);
    const mtgo = {...item, deck: {...item.deck, source: undefined}};
    assert.equal(JSON.parse(reader.landingFeatureDetail(mtgo)).averageDeck.sample_size, 99);
  }
});

test("weekly summary replaces only the exact deck token with its localized link", () => {
  const { landingSummaryText } = landingFunctions("zh");
  const html = landingSummaryText({
    text: { zh: "前文 deck:aaaaaaaaaaaaaaaaaaaa 后文", en: "Before deck:aaaaaaaaaaaaaaaaaaaa after" },
    deck_links: [{
      token: "deck:aaaaaaaaaaaaaaaaaaaa",
      label: { zh: "套牌 · 牌手 · 第1名", en: "Deck · Player · Rank 1" },
      deck: { event_id: "42", final_rank: 1 },
    }],
  }, "2026-W33");

  assert.match(html, /^前文 <a /);
  assert.match(html, />套牌 · 牌手 · 第1名<\/a> 后文$/);
  assert.match(html, /product=mtgo-landing/);
  assert.match(html, /section=features/);
  assert.match(html, /feature=deck%3Aaaaaaaaaaaaaaaaaaaaa/);
  assert.match(html, /data-landing-feature-destination="deck:aaaaaaaaaaaaaaaaaaaa"/);
  assert.match(html, /data-landing-feature-week="2026-W33\.json"/);
  assert.doesNotMatch(html, />前文/);
});

test("summary links show the full result even after a generic caption", () => {
  const token = "deck:aaaaaaaaaaaaaaaaaaaa";
  const label = { zh: "格利极节奏 · manohito · 第4名", en: "Grixis Tempo · manohito · Rank 4" };
  for (const [lang, prefix, suffix, expected] of [
    ["zh", "四强：", "。", "四强："],
    ["zh", "（查看牌表", "）", "（"],
    ["zh", "（查看冠军牌表", "）", "（"],
    ["zh", "（牌表", "）", "（"],
    ["en", "(View decklist", ")", "("],
    ["en", "(decklist", ")", "("],
    ["en", "See the winning decklist", ".", "See "],
  ]) {
    const { landingSummaryText } = landingFunctions(lang);
    const html = landingSummaryText({
      text: { [lang]: prefix + token + suffix },
      deck_links: [{ token, label }],
    }, "2026-W52");
    assert.equal(html.replace(/<[^>]+>/g, ""), expected + label[lang] + suffix);
    assert.ok(html.includes(">" + label[lang] + "</a>"));
  }
});

test("a cited Melee link retains its external destination and visible result", () => {
  const { landingSummaryText } = landingFunctions("en");
  const token = "deck:aaaaaaaaaaaaaaaaaaaa";
  const html = landingSummaryText({
    text: { en: "See the decklist" + token + "." },
    deck_links: [{ token, label: {en: "Boros · Player · Rank 2"}, decklist_url: "https://melee.gg/Decklist/View/42" }],
  }, "2026-W52");
  assert.ok(html.includes('href="https://melee.gg/Decklist/View/42">Boros · Player · Rank 2</a>'));
  assert.doesNotMatch(html, /data-landing-feature-destination/);
});

test("a legacy noncanonical token retains the exact Top 8 fallback", () => {
  const { landingSummaryText } = landingFunctions("en");
  const html = landingSummaryText({
    text: { zh: "", en: "Legacy deck:old" },
    deck_links: [{
      token: "deck:old",
      label: { zh: "", en: "Legacy Deck" },
      deck: { event_id: "42", final_rank: 3 },
    }],
  }, "2026-W27");

  assert.match(html, /product=mtgo-top8/);
  assert.match(html, /detail=42%3A3/);
  assert.doesNotMatch(html, /data-landing-feature-destination/);
});

test("explicit summary cards reuse preview attributes and escape surrounding prose", () => {
  const { landingSummaryText } = landingFunctions("zh");
  const html = landingSummaryText({ text: { zh: '<b>正文</b> [[card:Dispatch|迅速了结]]；普通 Dispatch', en: '' } }, "2026-W36");
  assert.match(html, /&lt;b&gt;正文&lt;\/b&gt;/);
  assert.match(html, /data-card-image=/);
  assert.match(html, /data-card-url=/);
  assert.match(html, />迅速了结<\/a>；普通 Dispatch$/);
  assert.equal((html.match(/class="card-link"/g) || []).length, 1);
});

test("environment direction uses the accepted five-point movement boundary", () => {
  const { landingDirection } = landingFunctions();

  assert.equal(landingDirection({
    current: { share: 0.12 }, previous_four_weeks: { share: 0.06 },
  }, true).className, "up");
  assert.equal(landingDirection({
    current: { share: 0.12 }, previous_four_weeks: { share: 0.09 },
  }, true).className, "steady");
  assert.equal(landingDirection({
    current: { share: 0.03 }, previous_four_weeks: { share: 0.09 },
  }, true).className, "down");
});

test("environment rows render three shares and never expose raw counts", () => {
  const { landingEnvironmentRows } = landingFunctions();
  const html = landingEnvironmentRows({
    comparison: { available: true },
    environment: {
      rows: [{
        archetype_id: "deck-one",
        display_name: "Deck One",
        key_cards: [],
        current: { count: 17, denominator: 129, share: 0.1318 },
        previous_week: { count: 1, denominator: 122, share: 0.0082 },
        previous_four_weeks: { count: 2, denominator: 469, share: 0.0043 },
      }],
    },
  });

  assert.match(html, /13\.2%/);
  assert.match(html, /0\.8%/);
  assert.match(html, /0\.4%/);
  assert.doesNotMatch(html, />17</);
  assert.doesNotMatch(html, />129</);
  assert.doesNotMatch(html, />469</);
});

test("representative cards keep shared inline art but localize preview images and links", () => {
  const representativeCards = {
    standard: {
      "deck-one": [{ name: "Card One", image: "../images/card-one.jpg" }],
    },
  };
  const loadedContext = {
    representativeCards,
    localizedImages: { "Card One": "https://images.mtgch.com/zhs/full-card.webp" },
    localizedLinks: { "Card One": "https://mtgch.com/card/TST/1/" },
  };
  const row = { archetype_id: "deck-one", key_cards: [{ name: "Card One" }] };
  const zh = landingFunctions("zh", loadedContext).landingRepresentatives(row);
  const en = landingFunctions("en", loadedContext).landingRepresentatives(row);

  for (const html of [zh, en]) {
    assert.match(html, /data-progressive-image="assets\/images\/card-one\.jpg"/);
  }
  assert.match(zh, /data-card-image="https:\/\/images\.mtgch\.com\/zhs\/full-card\.webp"/);
  assert.match(zh, /href="https:\/\/mtgch\.com\/card\/TST\/1\/"/);
  assert.match(zh, /data-card-url="https:\/\/mtgch\.com\/card\/TST\/1\/"/);
  assert.match(zh, /data-card-provider="mtgch"/);
  assert.match(en, /data-card-image="https:\/\/api\.scryfall\.com\/cards\/named\?exact=Card%20One&amp;format=image&amp;version=normal"/);
  assert.match(en, /href="https:\/\/scryfall\.com\/search/);
  assert.match(en, /data-card-provider="scryfall"/);
});

test("Landing detail titles use the subtype that owns the displayed best deck", () => {
  const { landingEnvironmentDetailTitle } = landingFunctions();
  const row = { archetype_id: "combo" };

  assert.equal(landingEnvironmentDetailTitle(row, {
    parent_id: "combo",
    id: "direct-child",
  }), "direct-child");

  assert.equal(landingEnvironmentDetailTitle(row, {
    best_deck: { player: "Player", event_id: "42", final_rank: 5 },
    subtypes: [
      { id: "first", best_deck: { player: "Other", event_id: "41", final_rank: 1 } },
      { id: "matching-child", best_deck: { player: "Player", event_id: "42", final_rank: 5 } },
    ],
  }), "matching-child");
});

test("feature history reads only the Landing-owned week document", () => {
  const { landingFeatureItems } = landingFunctions();
  const current = {
    featureDocument: { features: { items: [{ order: 1 }] } },
  };
  const empty = {
    featureDocument: { features: { items: [] } },
  };

  assert.equal(landingFeatureItems(current).length, 1);
  assert.equal(landingFeatureItems(empty).length, 0);
});

test("a reviewed feature keeps one disclosure action and four separate card links", () => {
  const { landingFeatureHtml } = landingFunctions();
  const html = landingFeatureHtml({
    category: "new_deck",
    order: 1,
    destination_id: "deck:aaaaaaaaaaaaaaaaaaaa",
    archetype_id: "new-deck",
    subtype_id: null,
    display_name: "New Deck",
    headline: { zh: "新套牌标题", en: "New deck headline" },
    positioning: { zh: "[[card:Dispatch|迅速了结]]与[[card:Test Card|<script>]]", en: "Positioning" },
    featured_cards: ["A", "B", "C", "D"].map(name => ({ name })),
    deck: {},
  });

  assert.equal((html.match(/data-landing-feature-toggle=/g) || []).length, 1);
  assert.equal((html.match(/data-progressive-image=/g) || []).length, 4);
  assert.match(html, /<\/button><span class="landing-feature-media">/);
  assert.equal((html.match(/data-retry-feature-images/g) || []).length, 1);
  assert.match(html, /迅速了结与&lt;script&gt;/);
  assert.doesNotMatch(html, /\[\[card:|<script>/);
  assert.doesNotMatch(html.match(/<button[^>]*class="landing-feature-toggle"[\s\S]*?<\/button>/)[0], /<a /);
  assert.match(html, /data-retry-feature-images hidden>card\.image_retry_group<\/button>/);
});

test("recent Feature cards use one cached source for inline and preview images", () => {
  const localPath = "assets/card-cache/v1/images/card.jpg";
  const { landingFeatureCard } = landingFunctions("zh", {
    featureImageCache: { "Cached Card": localPath },
  });

  const html = landingFeatureCard({ name: "Cached Card" }, 0);

  assert.match(html, new RegExp(`data-card-image="${localPath}"`));
  assert.match(html, new RegExp(`data-progressive-image="${localPath}"`));
  assert.match(html, /href="https:\/\/scryfall\.com\/search/);
});

test("uncached Feature cards retain the exact Scryfall image request", () => {
  const { landingFeatureCard } = landingFunctions();

  const html = landingFeatureCard({ name: "Older Card" }, 0);

  assert.match(html, /data-card-image="https:\/\/api\.scryfall\.com\/cards\/named\?exact=Older%20Card&amp;format=image&amp;version=normal"/);
  assert.match(html, /data-progressive-image="https:\/\/api\.scryfall\.com\/cards\/named\?exact=Older%20Card&amp;format=image&amp;version=normal"/);
});

test("retained Landing freshness does not mix newer companion facts", () => {
  const { landingFreshness } = landingFunctions();
  const html = landingFreshness({
    week: { start: "2026-08-10", end: "2026-08-16" },
    populations: { current: { event_count: 8, high_score_count: 129, top8_count: 64 } },
  }, null, null);

  assert.match(html, /2026-08-10 – 2026-08-16/);
  assert.match(html, /data-freshness-key="events"[\s\S]*?<b>8<\/b>/);
  assert.match(html, /data-freshness-key="decks"[\s\S]*?<b>freshness\.unknown<\/b>/);
  assert.match(html, /data-freshness-key="high-score"[\s\S]*?<b>129<\/b>/);
  assert.match(html, /data-freshness-key="top8"[\s\S]*?<b>64<\/b>/);
  assert.match(html, /data-freshness-key="high-score-completeness"[\s\S]*?freshness\.unknown/);
});
