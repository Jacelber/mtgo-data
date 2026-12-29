const test = require('node:test');
const assert = require('node:assert/strict');
const { checkCopy } = require('../../tools/landing_copy_check.cjs');
const token = 'deck:' + 'a'.repeat(20);
const item = {text: {zh: `[[card:Dispatch|迅速了结]]：${token}`},
  deck_links: [{token, label: {zh: '某牌手'}}]};
const resolve = () => ({displayName: '迅速了结', linkUrl: 'https://mtgch.com/card/NPH/5/'});
const paragraph = {text: '迅速了结：某牌手',
  cards: [{text: '迅速了结', href: 'https://mtgch.com/card/NPH/5/'}],
  decks: [{token, text: '某牌手', before: '：', after: ''}]};

test('generic deck captions cannot replace the visible result label', () => {
  const label = {zh: '黑白牺牲 · SoulStrong · 第1名', en: 'Orzhov Sacrifice · SoulStrong · Rank 1'};
  for (const [lang, prefix, short] of [['zh', '查看冠军牌表', '牌表'], ['en', 'View decklist', 'decklist']]) {
    const source = {text: {[lang]: prefix + token}, deck_links: [{token, label}]};
    const observed = text => [{cards: [], decks: [{token, text}], text}];
    assert.deepEqual(checkCopy([source], lang, resolve, observed(label[lang])), []);
    assert.ok(checkCopy([source], lang, resolve, observed(short)).length);
  }
});

test('body links require the correct card target and no visible deck wrapper', () => {
  assert.deepEqual(checkCopy([item], 'zh', resolve, [paragraph]), []);
  assert.deepEqual(checkCopy([item], 'zh', resolve, [{...paragraph,
    cards: [{href: paragraph.cards[0].href, text: paragraph.cards[0].text}]}]), []);
  for (const patch of [
    {cards: []},
    {cards: [{text: '迅速了结', href: 'https://mtgch.com/card/WRONG/1/'}]},
    {decks: [{token, text: '某牌手', before: '：[', after: ']'}]},
    {text: '[[card:Dispatch|迅速了结]]'},
  ]) assert.ok(checkCopy([item], 'zh', resolve, [{...paragraph, ...patch}]).length);
});
