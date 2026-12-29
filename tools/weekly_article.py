"""Private weekly writing materials. No network calls, approvals or website writes."""
from __future__ import annotations

from base64 import b64encode
from datetime import timedelta
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from mtgmeta.config import load_format_registry
from mtgmeta.mtgo.landing_editorial import DECK_TOKEN_PATTERN
from mtgmeta.mtgo.landing_tabletop import deck_catalog
from mtgmeta.mtgo.publication import require_private_output, week_monday
from mtgmeta.mtgo.review_submission import preview_packet
from tools.weekly_article_images import formats_for, read

ROOT = Path(__file__).resolve().parents[1]
LABELS = {"standard": "标准", "pioneer": "先驱", "modern": "摩登", "pauper": "纯铁", "legacy": "薪传"}
TITLES = {"draft": "写作初稿", "handoff": "网站中文交接稿", "review": "中英文网页审核", "recap": "每周写作复盘"}
GUIDANCE = {
    "draft": "供作者取舍。点击选稿依据或展开主备牌，无需逐项确认。",
    "handoff": "按作者定稿整理。需要改动时直接指出段落，无需下载转交。",
    "review": "核对英文、展示牌和顺序。点击正文牌表链接查看对应短评，可展开主备牌。请在会话中反馈。",
    "recap": "按赛事和最终名次对齐不同构筑。保留当周取舍和下周复查项，无需再次确认。",
}
CATEGORIES = {"new_technology": "新科技", "new_deck": "新套牌"}


def plain(text):
    return re.sub(r"\[\[card:[^|\]]+\|([^\]]+)\]\]", r"\1", text)


def description(deck):
    name = deck.get("event_name", "MTGO")
    return f'{name} {deck["event_id"]}　第{deck["final_rank"]}名　{deck["player"]}'


def selected_cards(deck, names):
    if len(names) != 4 or len(set(names)) != 4:
        raise ValueError("Each Feature needs four distinct cards")
    result = []
    for name in names:
        amounts = []
        for zone, label in (("main_deck", "主牌"), ("side_deck", "备牌")):
            qty = sum(c["qty"] for c in deck[zone] if c["name"] == name)
            if qty:
                amounts.append(f"{label}{qty}张")
        if not amounts:
            raise ValueError(f"{description(deck)} lacks {name}")
        result.append(f"{name}（{'，'.join(amounts)}）")
    return result


def verify_top8(source, site, fmt, week):
    table = read(site / f"stats/{fmt}/mtgo/top8/{week}.json")
    if (table["classifier_digest"] != source["bindings"]["classifier_digest"]
            or sorted(e["event_id"] for e in table["events"]) != sorted(source["bindings"]["source_event_ids"])):
        raise ValueError(f"{fmt}: event set or classification changed")
    rows = {(e["event_id"], p["rank"]): p for e in table["events"] for p in e["placements"]}
    for deck in source["all_top8"]:
        row = rows[deck["event_id"], deck["final_rank"]]
        actual = row["exact_deck"]
        if (not actual or actual["player"] != deck["player"]
                or deck["parent_id"] != row["identity"]["parent_id"]
                or deck.get("subtype_id") != row["identity"].get("subtype_id")
                or not same_cards(deck, actual, "sideboard")):
            raise ValueError(f"{fmt}: stale Top 8 deck {description(deck)}")


def same_cards(left, right, side="side_deck"):
    def counts(cards):
        return sorted((c["name"], c["qty"]) for c in cards)
    return (counts(left["main_deck"]) == counts(right["main_deck"])
            and counts(left["side_deck"]) == counts(right[side]))


def source_material(source, fmt, week, site, notes, stage):
    """Suggestions and author's copy use the existing source shape. Never mutate it."""
    stats = read(site / f"stats/{fmt}/mtgo/range_1w.json")
    monday = week_monday(week)
    if (source["week"]["id"] != week or stats["format"] != fmt
            or stats["period"]["start"] != monday.isoformat()
            or stats["period"]["end"] != (monday + timedelta(days=6)).isoformat()
            or source["bindings"]["classifier_digest"] != stats["classifier_digest"]):
        raise ValueError(f"{fmt}: stale source or site")
    verify_top8(source, site, fmt, week)
    catalog = {d["token"]: d for d in deck_catalog(source)}
    review = source["review"]
    paragraphs = [plain(i["text"]["zh"]) for i in review["top_copy"]["items"]]
    features = review["features"]
    if not features["items"] and not features.get("explicit_empty"):
        raise ValueError(f"{fmt}: missing Feature decision differs from an empty selection")
    if features["items"] and features.get("explicit_empty"):
        raise ValueError(f"{fmt}: contradictory Feature selection")
    names = {r["identity_id"]: r["display"]["zh"]
             for r in read(site / f"stats/{fmt}/archetype_names.json")["names"]}
    selected = {}
    for item in features["items"]:
        token = item["destination_id"]
        deck = catalog[token]
        if (token in selected or not DECK_TOKEN_PATTERN.fullmatch(token)
                or (deck["parent_id"], deck.get("subtype_id")) != (item["parent_id"], item.get("subtype_id"))):
            raise ValueError(f"{fmt}: duplicate or mismatched selection {token}")
        identity = "/".join(x for x in (deck["parent_id"], deck.get("subtype_id")) if x)
        title = notes.get("titles", {}).get(token) or names.get(identity) or deck["display_name"]
        reason = notes.get("reasons", {}).get(token, "")
        if stage == "draft" and not reason.strip():
            raise ValueError(f"{fmt}: missing selection rationale for {token}")
        if not item["positioning"]["zh"].strip():
            raise ValueError(f"{fmt}: missing short copy for {token}")
        selected[token] = dict(title=title, category=CATEGORIES[item["category"]], deck=deck,
                               short=item["positioning"]["zh"], reason=reason,
                               cards=selected_cards(deck, item["featured_cards"]))
    if not paragraphs or any(not t.strip() for t in paragraphs):
        raise ValueError(f"{fmt}: missing Chinese copy")
    if set(DECK_TOKEN_PATTERN.findall(" ".join(paragraphs))) - selected.keys():
        raise ValueError(f"{fmt}: unresolved deck reference")
    return {"paragraphs": paragraphs, "features": selected}


def published_material(site, fmt, week):
    doc = read(site / f"stats/{fmt}/mtgo/landing/current.json")
    if doc["week"]["id"] != week or doc["format"] != fmt:
        raise ValueError(f"{fmt}: unexpected Landing week or format")
    selected = {}
    for item in doc["features"]["items"]:
        selected[item["destination_id"]] = dict(
            title=item["headline"]["zh"], english=item["headline"]["en"], deck=item["deck"],
            short=item["positioning"]["zh"], translation=item["positioning"]["en"],
            category=CATEGORIES[item["category"]],
            cards=selected_cards(item["deck"], [c["name"] for c in item["featured_cards"]]))
    lines = doc["weekly_summary"]["items"]
    return dict(paragraphs=[plain(i["text"]["zh"]) for i in lines],
                deck_labels={link["token"]: link["label"] for i in lines for link in i.get("deck_links", [])},
                english=[plain(i["text"]["en"]) for i in lines], features=selected)


def card_images(site, resources, item):
    deck = item["deck"]
    names = [r["name"] for r in resources]
    if selected_cards(deck, names) != item["cards"]:
        raise ValueError("Mismatched preview card order")
    images = []
    for resource in resources:
        path = (site / resource["image"]).resolve()
        if not path.is_relative_to(site / "assets"):
            raise ValueError("Expected local preview card art")
        data = path.read_bytes()
        if sha256(data).hexdigest() != resource["sha256"]:
            raise ValueError("Changed preview card resource")
        mime = "jpeg" if data.startswith(b"\xff\xd8") else "png" if data.startswith(b"\x89PNG") else "webp"
        images.append(f'<img alt="{escape(resource["name"])}" src="data:image/{mime};base64,{b64encode(data).decode()}">')
    return "<figure>" + "".join(images) + "</figure>"


def deck_html(deck, lookup):
    sections = []
    for zone, label in (("main_deck", "主牌"), ("side_deck", "备牌")):
        cards = deck[zone]
        rows = []
        for card in cards:
            name = card["name"]
            zh = lookup.get(name, {}).get("zh_name")
            rows.append(f'{card["qty"]}　{escape(zh + " / " if zh and zh != name else "")}{escape(name)}')
        sections.append(f'<div><b>{label} {sum(c["qty"] for c in cards)}</b><br>' + "<br>".join(rows) + "</div>")
    return '<details><summary>查看主备牌</summary><div class="pair">' + "".join(sections) + "</div></details>"


def review_line(value, fmt, language, labels):
    """Use the published result label, including for older captioned tokens."""
    placeholder = (r"查看(?:冠军)?牌表|(?:^|(?<=[（(]))牌表" if language == "zh"
                   else r"\b(?:View |See the (?:winning )?)?decklist")

    def linked(match):
        caption, token = match.groups()
        prefix = "See " if caption and caption.startswith("See ") else ""
        label = labels[token][language]
        return f'{prefix}<a href="#{fmt}-{token[5:]}">{escape(label)}</a>'

    return re.sub(f"({placeholder})?({DECK_TOKEN_PATTERN.pattern})", linked, escape(value))


def section(site, fmt, material, lookup, url=None):
    selected = material["features"]
    bilingual = "english" in material
    parts, text = [], []
    if bilingual and url:
        for language, label in (("zh", "中文网页"), ("en", "English")):
            parts.append(f'<a href="{escape(url)}/index.html?format={fmt}&amp;product=mtgo-landing&amp;lang={language}"'
                         f' target="_blank" rel="noopener">{label} ↗</a>　')

    def linked(match):
        token = match.group()
        title = selected[token]["title"]
        return f'<a href="#{fmt}-{token[5:]}">〔{escape(title)}〕</a>'

    for i, line in enumerate(material["paragraphs"]):
        text.append(DECK_TOKEN_PATTERN.sub(lambda m: "（" + description(selected[m.group()]["deck"]) + "）", line))
        if bilingual:
            zh = review_line(line, fmt, "zh", material["deck_labels"])
            en = review_line(material["english"][i], fmt, "en", material["deck_labels"])
            parts.append(f'<div class="pair"><p>{zh}</p><p>{en}</p></div>')
        else:
            parts.append(f"<p>{DECK_TOKEN_PATTERN.sub(linked, escape(line))}</p>")
    subjects = preview_packet(site, fmt)["dimensions"]["final_page"]["image_subjects"] if bilingual else {}
    if not selected:
        text.append("本周无 Feature。")
        parts.append("<p>本周无 Feature。</p>")
    for token, item in selected.items():
        deck = item["deck"]
        label = item["title"] + "　·　" + item["category"]
        displayed = []
        for card in item["cards"]:
            zh = lookup.get(card.rsplit("（", 1)[0], {}).get("zh_name")
            displayed.append(f"{zh} / {card}" if zh else card)
        text.extend([label + "　" + description(deck), item["short"], "；".join(displayed)])
        if bilingual:
            label += "　" + item["english"]
        parts.append(f'<article id="{fmt}-{token[5:]}"><h3>{escape(label)}</h3><small>{escape(description(deck))}</small>')
        if bilingual:
            parts.append(f'<div class="pair"><p>{escape(item["short"])}</p><p>{escape(item["translation"])}</p></div>')
            parts.append(card_images(site, subjects["feature:" + token]["en"], item))
        else:
            parts.append(f'<p>{escape(item["short"])}</p>')
        parts.append('<small>' + escape("；".join(displayed)) + '</small>')
        if item.get("reason"):
            parts.append(f'<details><summary>选稿依据</summary>{escape(item["reason"])}</details>')
        parts.append(deck_html(deck, lookup) + "</article>")
    return "".join(parts), text


def compare(first, last):
    """Keep different lists of one archetype separate, including two on the same day."""
    def index(items):
        result = {}
        for item in items.values():
            d = item["deck"]
            key = (d.get("source", "mtgo"), str(d["event_id"]), d["final_rank"])
            if key in result:
                raise ValueError("Duplicate event and placement")
            result[key] = item
        return result
    left, right = index(first), index(last)
    changes = []
    for key in dict.fromkeys([*left, *right]):
        a, b = left.get(key), right.get(key)
        item = b or a
        if a and b:
            diff = [label for field, label in (("title", "名称"), ("category", "属性"), ("short", "短评"),
                                              ("cards", "展示牌")) if a[field] != b[field]]
            if not same_cards(a["deck"], b["deck"]):
                diff.append("牌表内容")
            status = "、".join(diff) + "变化" if diff else "保留"
        else:
            status = "仅初稿" if a else "定稿新增"
        changes.append(dict(title=item["title"], location=description(item["deck"]), status=status,
                            before=a["short"] if a else "", after=b["short"] if b else "",
                            old_cards=a["cards"] if a else [], new_cards=b["cards"] if b else []))
    return changes


def recap(first, final, notes):
    changes = compare(first["features"], final["features"])
    parts = []
    for item in changes:
        parts.append(f'<p><b>{escape(item["title"])}　{item["status"]}</b>　{escape(item["location"])}</p>')
        if item["before"] != item["after"]:
            parts.append('<div class="pair"><p><b>初稿</b>　' + escape(item["before"] or "—") +
                         "</p><p><b>定稿</b>　" + escape(item["after"] or "—") + "</p></div>")
        if item["old_cards"] != item["new_cards"]:
            parts.append('<details><summary>展示牌调整</summary>初稿　' + escape(" / ".join(item["old_cards"]) or "—")
                         + "<br>定稿　" + escape(" / ".join(item["new_cards"]) or "—") + "</details>")
    for field in ("assessment", "next_week", "article"):
        if not isinstance(notes.get(field, []), list) or not all(isinstance(t, str) for t in notes.get(field, [])):
            raise ValueError(f"Expected a list of paragraphs for {field}")
    for label in ("assessment", "next_week"):
        if notes.get(label):
            parts.append("<h3>" + ("逐段判断" if label == "assessment" else "下周复查") + "</h3>")
            parts.extend(f"<p>{escape(line)}</p>" for line in notes[label])
    for label, lines in (("写作初稿", first["paragraphs"]), ("公众号定稿", notes.get("article", [])),
                         ("网站定稿", final["paragraphs"])):
        if lines:
            parts.append(f"<details><summary>{label}</summary>")
            parts.extend("<p>" + escape(DECK_TOKEN_PATTERN.sub("", t)) + "</p>" for t in lines)
            parts.append("</details>")
    return "".join(parts), changes


STYLE = """
*{box-sizing:border-box}body{max-width:1160px;margin:auto;padding:30px 4% 80px;color:#193333;background:#fbfaf6;
font:16px/1.8 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere}nav{display:flex;justify-content:space-around;
position:sticky;top:0;z-index:3;background:#123f3c;padding:10px;border-radius:6px}nav a{color:white}a,summary{color:#05655e;
cursor:pointer;font-weight:600}h2,article{border-top:1px solid #95b6ae;padding-top:12px;scroll-margin:62px}
h2{margin:36px 0 12px}small,b{color:#85501e}article{margin-top:22px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:24px}
.shares .scroll{overflow:auto;max-height:340px;margin-top:8px}
.shares table{width:100%;border-spacing:0;white-space:nowrap;font:14px/1.5 system-ui;font-variant-numeric:tabular-nums}
.shares th,.shares td{padding:4px 10px;text-align:right;border-bottom:1px solid #d3dfda}
.shares th:first-child{position:sticky;left:0;text-align:left;background:white}
.shares thead{position:sticky;top:0;z-index:1}.shares thead tr th,.shares thead th:first-child{background:#e3efec;color:#174a45}
.shares td:nth-child(-n+3){font-weight:600;color:#06584b;background:#eff8f4}
.shares tbody tr:hover>*{background:#fff2da}
details{background:white;border:1px solid #d3dfda;padding:12px;margin:12px 0}figure{margin:14px 0;display:grid;
grid-template-columns:repeat(4,1fr);gap:10px}img{width:100%}@media(max-width:660px){.pair{grid-template-columns:1fr;
gap:0}figure{grid-template-columns:1fr 1fr}body{font-size:15px}}
"""


def environment_table(images, fmt, week, stats):
    """Use the article's parent rows and pooled denominators, including Other."""
    if images is None:
        raise ValueError("Draft requires --images from article-images")
    data = read(images / fmt / "table-data.json")
    monday = week_monday(week)
    period = [(monday - timedelta(days=n)).isoformat() for n in (28, 1)]
    totals = data["totals"]
    if (data["week"] != week or data["format"] != fmt or data["draft_note"]
            or data["classifier_digest"] != stats["classifier_digest"]
            or data["group_by"] != "parent" or data["four_week_period"] != period
            or data["four_week_method"] != "pooled_raw_counts_excluding_current_week"
            or data["current_period"] != [stats["period"]["start"], stats["period"]["end"]]
            or totals[0] != [stats["total_high_score"], stats["total_top8"]]):
        raise ValueError(f"{fmt}: stale or incompatible article share table")
    parts = ['<details class="shares" open><summary>环境占比 · 按父类汇总</summary>',
             '<div class="scroll" tabindex="0"><table><thead><tr><th>套牌</th>']
    for label in ("本周", "上周", "此前4周"):
        parts.append(f"<th>{label}高分</th><th>{label}八强</th>")
    parts.append("</tr></thead><tbody>")
    current = {r["id"]: [r["high_score_count"], r["top8_count"]] for r in stats["archetypes"]}
    sums = [[0, 0] for _ in range(3)]
    for row in data["rows"]:
        if row["identity"] is not None:
            parent, subtype = row["identity"]
            if subtype is not None or row["counts"][0] != current.get(parent, [0, 0]):
                raise ValueError(f"{fmt}: stale article counts for {parent}")
        parts.append(f'<tr><th scope="row">{escape(row["name"])}</th>')
        for counts, denominators, subtotal in zip(row["counts"], totals, sums, strict=True):
            for j, n, total in zip(range(2), counts, denominators, strict=True):
                if type(n) is not int or type(total) is not int or not 0 <= n <= total:
                    raise ValueError(f"{fmt}: invalid article share count")
                subtotal[j] += n
                value = f"{n / total * 100:.1f}%" if total else "—"
                parts.append(f'<td title="{n} / {total}">{value}</td>')
        parts.append("</tr>")
    if sums != totals:
        raise ValueError(f"{fmt}: incomplete article share table")
    parts.append('</tbody></table></div>')
    parts.append(f'<small>此前四周为 {period[0]} 至 {period[1]}，合并原始数量计算。'
                 '高分和八强各按对应总数计算，悬停可查数量。</small></details>')
    return "".join(parts)


def render(stage, plan, site, output, *, sources, notes, draft=None, url=None, images=None):
    for root in (ROOT, site):
        require_private_output(root, output / "index.html")
    if output.is_relative_to(site) or any(output.is_relative_to(ROOT / d) for d in ("stats", "data")):
        raise ValueError("Keep private editorial files outside site and data trees")
    if url:
        parts = urlsplit(url)
        if (stage != "review" or parts.scheme != "http" or parts.hostname not in {"localhost", "127.0.0.1"}
                or parts.username or parts.password or parts.path.strip("/") or parts.query or parts.fragment):
            raise ValueError("Expected a loopback preview origin")
        url = url.rstrip("/")
    week = plan["week"]
    week_monday(week)
    formats = formats_for(plan, load_format_registry(ROOT / "configs/formats.yaml"))
    writing = stage in ("draft", "handoff")
    by_format = {s["format"]: s for s in sources}
    if len(by_format) != len(sources) or set(by_format) != (set(formats) if writing else set()):
        raise ValueError("Provide one source per planned format for draft or handoff only")
    if stage == "recap":
        if not draft:
            raise ValueError("Original writing draft required for comparison")
        previous = read(draft / "material.json")
        if previous["stage"] != "draft" or previous["week"] != week or not set(formats) <= previous["formats"].keys():
            raise ValueError("The original draft must cover this week and scope")
    lookup = read(site / "assets/card-localization/cards.json") if stage != "recap" else {}
    title = week + "　" + TITLES[stage]
    body = [f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{title}</title><style>{STYLE}</style>',
            f'<body><small>猫猫万智周报　/　私有材料</small><h1>{title}</h1><p>{GUIDANCE[stage]}</p><nav>']
    body.extend(f'<a href="#{f}">{LABELS.get(f, f)}</a>' for f in formats)
    body.append("</nav>")
    text = [title]
    record = {"week": week, "stage": stage, "formats": {}, "notes": notes}
    result = {"week": week, "stage": stage, "page": str(output / "index.html"), "features": {}}
    for fmt in formats:
        label = LABELS.get(fmt, fmt)
        body.append(f'<h2 id="{fmt}">{label}</h2>')
        if stage == "draft":
            stats = read(site / f"stats/{fmt}/mtgo/range_1w.json")
            body.append(environment_table(images, fmt, week, stats))
        note = notes.get(fmt, {})
        material = (source_material(by_format[fmt], fmt, week, site, note, stage)
                    if writing else published_material(site, fmt, week))
        if stage == "recap":
            html, changes = recap(previous["formats"][fmt], material, note)
            material["changes"] = changes
        else:
            html, lines = section(site, fmt, material, lookup, url)
            text.extend([label, *lines])
        body.append(html)
        record["formats"][fmt] = material
        result["features"][fmt] = len(material["features"])
    output.mkdir(parents=True, exist_ok=False)
    (output / "index.html").write_text("".join(body) + "</body></html>", encoding="utf-8")
    (output / "material.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    if writing:
        (output / "copy.txt").write_text("\n\n".join(text), encoding="utf-8")
        result["copy"] = str(output / "copy.txt")
    return result
