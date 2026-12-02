"""Link exact card names in owner prose without changing the displayed text."""
from collections import defaultdict
import re

CARD_TOKEN = re.compile(r"\[\[card:([^|\[\]\r\n]+)\|([^\[\]\r\n]+)\]\]")
TOKEN = re.compile(CARD_TOKEN.pattern + r"|deck:[0-9a-f]{20}")
ASCII_WORD = re.compile(r"[A-Za-z0-9_]")


def validate_card_tokens(value, catalog, card_aliases=None):
    """Reject manually authored card tokens that disagree with the canonical lookup."""
    if isinstance(value, dict):
        for item in value.values():
            validate_card_tokens(item, catalog, card_aliases)
        return
    if isinstance(value, list):
        for item in value:
            validate_card_tokens(item, catalog, card_aliases)
        return
    if not isinstance(value, str):
        return
    for match in CARD_TOKEN.finditer(value):
        english, displayed = match.groups()
        entry = catalog.get(english)
        if not isinstance(entry, dict) or not entry.get('zh_name'):
            raise ValueError(f'Card token is absent from the canonical localization: {english}')
        if displayed not in {english, entry['zh_name']} and (card_aliases or {}).get(displayed) != english:
            raise ValueError(
                f'Card token name mismatch: {english} cannot be displayed as {displayed}; '
                f"expected {entry['zh_name']}"
            )


def link_card_names(text, catalog, confirmed_names=(), non_card_phrases=(), *, card_aliases=None):
    """Return internal tokens and ambiguous names; preserve existing tokens.

    Catalog is the shared bilingual card lookup, not a format whitelist.
    Single-word English names require explicit context to avoid words such as
    Consider or Island becoming links accidentally.
    """
    validate_card_tokens(text, catalog, card_aliases)
    identities = defaultdict(set)
    for english, entry in catalog.items():
        identities[english].add(english)
        chinese = entry.get('zh_name')
        if chinese:
            identities[chinese].add(english)
    if not identities:
        return text, []
    # A split/adventure entry and its front face are one card, not a name clash.
    for name, matches in identities.items():
        fronts = {value.split(' // ')[0] for value in matches}
        if len(fronts) == 1 and next(iter(fronts)) in matches:
            identities[name] = fronts
    names = sorted(identities, key=lambda n: (-len(n), n))
    pattern = re.compile('|'.join(re.escape(n) for n in names))
    ambiguous = set()

    def replace_segment(segment):
        def replace(match):
            name = match.group()
            is_chinese = bool(re.search(r'[\u3400-\u9fff]', name))
            if not is_chinese:
                before = segment[match.start()-1:match.start()] if match.start() else ''
                after = segment[match.end():match.end()+1]
                if (before and ASCII_WORD.fullmatch(before)) or (after and ASCII_WORD.fullmatch(after)):
                    return name
            if len(identities[name]) != 1 or (not is_chinese and ' ' not in name and name not in confirmed_names):
                ambiguous.add(name)
                return name
            english = next(iter(identities[name]))
            return f'[[card:{english}|{name}]]'
        return pattern.sub(replace, segment)

    output, offset = [], 0
    protected = [re.escape(phrase) for phrase in non_card_phrases if phrase]
    token = re.compile(TOKEN.pattern + ('|' + '|'.join(sorted(protected, key=len, reverse=True)) if protected else ''))
    for match in token.finditer(text):
        output.extend([replace_segment(text[offset:match.start()]), match.group()])
        offset = match.end()
    output.append(replace_segment(text[offset:]))
    return ''.join(output), sorted(ambiguous)


def prepare_copy(items, catalog, feature_aliases, confirmed_names=(), non_card_phrases=(), *, card_aliases=None):
    """Prepare numbered bilingual items; aliases belong to one caller scope."""
    output, questions = [], []
    for item in items:
        texts = {}
        for language, text in item['text'].items():
            def feature(match):
                alias = match[1]
                token = feature_aliases.get(alias)
                if not token or not re.fullmatch(r'deck:[0-9a-f]{20}', token):
                    raise ValueError(f'Unknown feature reference: {alias}')
                return token
            text = re.sub(r'【(F[1-9][0-9]*)】', feature, text)
            # Repair the old skill's wrapper, not arbitrary prose punctuation.
            text = re.sub(r'\[(deck:[0-9a-f]{20})\]', r'\1', text)
            texts[language], ambiguous = link_card_names(
                text, catalog, confirmed_names, non_card_phrases, card_aliases=card_aliases
            )
            questions.extend({'order': item['order'], 'language': language, 'name': name} for name in ambiguous)
        output.append({**item, 'text': texts})
    return output, questions
