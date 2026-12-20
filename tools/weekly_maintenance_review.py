"""Present retained maintenance facts using the established weekly review shell."""
from hashlib import sha256
import json
from pathlib import Path


def complete_suggestions(original, updates):
    """Apply Codex's remaining proposals only to the exact private review input."""
    if updates.get("sha256") != sha256(original).hexdigest():
        raise ValueError("Suggestions refer to a different snapshot")
    material = json.loads(original)
    labels = updates.get("labels")
    existing = material.get("suggestions")
    if not isinstance(labels, dict) or not isinstance(existing, dict) or labels.keys() - existing.keys():
        raise ValueError("Unknown suggestion reference")
    result = {**existing, **labels}
    if any(not isinstance(v, str) or not v.strip() or len(v) > 100 or len(v.splitlines()) != 1
           for v in result.values()):
        raise ValueError("Complete the missing classification names before review")
    return dict(material, suggestions=result)


def render_single(material, *, multi_scope=False):
    """Reopen a private MTGO-only snapshot without reclassifying or touching the packet."""
    from mtgmeta.color_review import review_rows
    if material.get("review_stage") != "classification" or "suggestions" not in material:
        raise ValueError("Expected a classification review")
    review = material["classification"]
    rows = review_rows(review["records"], review.get("color_reviews", {}))
    data = dict(material, classification=dict(review, records=rows))
    payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
    template = Path(__file__).with_name('weekly_review_web.html').read_text(encoding='utf-8')
    if multi_scope:
        template = template.replace('<nav>', '<nav><a href="../../index.html">返回赛制入口</a>')
    return template.replace('__REVIEW_DATA__', payload)


def render_review(material, *, kind, lookup=None, names=None):
    tools = Path(__file__).parent
    template = (tools / 'weekly_review_web.html').read_text(encoding='utf-8')
    # Reuse the pre-skill layout, table, search, reason cards and deck dialog.
    marker = '<script>\nconst D='
    if template.count(marker) != 1:
        raise ValueError('Weekly review shell changed; update its maintenance adapter')
    shell = template.split(marker, 1)[0]
    payload = json.dumps({'kind': kind, 'material': material,
                          'localization': lookup or {}, 'names': names or []}, ensure_ascii=False)
    shell = shell.replace('__REVIEW_DATA__', payload.replace('<', '\\u003c'))
    script = (tools / 'weekly_maintenance_review.js').read_text(encoding='utf-8')
    return shell + '<script>\n' + script + '\n</script></html>'
