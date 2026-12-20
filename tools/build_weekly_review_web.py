"""Build a private, read-only weekly review site from existing machine evidence."""
from pathlib import Path
import argparse
from datetime import datetime, timedelta
import json
import sys
import html
import re
from collections import Counter
from copy import deepcopy

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from mtgmeta.weekly_review import build_mtgo_weekly_review
from mtgmeta.mtgo import load_mtgo_context
from mtgmeta.mtgo import landing_screening, stats
from mtgmeta.mtgo.landing_editorial import build_top8_subject, MTGOLandingEditorialError
from mtgmeta.mtgo.normalize import load_rules_for_format
from mtgmeta.mtgo.publication import require_private_output
from mtgmeta.mtgo.stats import normalize_legacy_card_name
from mtgmeta.mtgo import review_submission as submissions


class FeatureReviewUnavailable(ValueError):
    """Requested Feature review was replaced with current classification material."""


def _period(monday, weeks):
    start = monday - timedelta(weeks=weeks - 1)
    return {
        'start': start.isoformat(),
        'end': (monday + timedelta(days=6)).isoformat(),
        'weeks': weeks,
    }


def _share_values(index, archetype_id, aggregate):
    item = index.get(archetype_id)
    if item is None:
        return {
            'high_score_count': 0,
            'high_score_share': 0.0 if aggregate['total_high_score'] else None,
            'top8_count': 0,
            'top8_share': 0.0 if aggregate['total_top8'] else None,
        }
    return {key: item[key] for key in (
        'high_score_count', 'high_score_share', 'top8_count', 'top8_share')}


def select_feature_share_rows(current, previous, rolling, names, *, threshold=0.02):
    """Select parent archetypes for the Feature context table using official shares."""
    aggregates = {'current': current, 'previous': previous, 'rolling': rolling}
    indexes = {
        key: {str(item['id']): item for item in aggregate['archetypes']}
        for key, aggregate in aggregates.items()
    }
    identity_ids = set().union(*(index.keys() for index in indexes.values()))
    rows = []
    for archetype_id in identity_ids:
        values = {
            key: _share_values(indexes[key], archetype_id, aggregates[key])
            for key in aggregates
        }
        current_above = (
            current['total_high_score'] > 0
            and values['current']['high_score_count'] / current['total_high_score'] > threshold
        )
        rolling_above = (
            rolling['total_high_score'] > 0
            and values['rolling']['high_score_count'] / rolling['total_high_score'] > threshold
        )
        if not (current_above or rolling_above):
            continue
        fallback = next(
            (indexes[key][archetype_id]['name'] for key in aggregates
             if archetype_id in indexes[key]),
            archetype_id,
        )
        display = names.get(archetype_id, {'en': fallback, 'zh': ''})
        rows.append({
            'archetype_id': archetype_id,
            'display': {'en': display.get('en') or fallback,
                        'zh': display.get('zh') or ''},
            **values,
        })
    rows.sort(key=lambda row: (
        -(row['current']['high_score_share'] or 0),
        row['display']['zh'] or row['display']['en'],
        row['archetype_id'],
    ))
    return rows


def build_feature_share_table(review):
    """Build reusable current/previous/four-week Feature context with stats formulas."""
    format_id, week = review['format'], review['week']
    try:
        monday = datetime.strptime(f'{week}-1', '%G-W%V-%u').date()
    except ValueError as exc:
        raise ValueError(f'无效的 ISO 周次：{week}') from exc
    rules = load_rules_for_format(ROOT, format_id)
    if stats.classifier_digest(rules) != review['classifier']['subject_digest']:
        raise ValueError('Feature 占比表与分类审阅使用的分类器版本不同。')
    events = stats.load_all_events(ROOT, format_id, public=False)
    weekly_records = [
        landing_screening.week_records(events, rules, monday - timedelta(weeks=offset))
        for offset in range(4)
    ]
    current_event_ids = sorted({record['event_id'] for record in weekly_records[0]})
    if current_event_ids != sorted(review['event_ids']):
        raise ValueError('Feature 占比表与分类审阅的本周赛事范围不同。')

    def aggregate(records):
        return stats.aggregate(records, include_archetype_ids=True, rules=rules)

    current = aggregate(weekly_records[0])
    previous = aggregate(weekly_records[1])
    rolling = aggregate([
        record for records in weekly_records for record in records
    ])
    names_path = ROOT / 'stats' / format_id / 'archetype_names.json'
    names_document = json.loads(names_path.read_text(encoding='utf-8'))
    names = {
        str(item['parent_id']): item['display']
        for item in names_document.get('names', [])
        if item.get('subtype_id') is None
    }
    return {
        'threshold': 0.02,
        'periods': {
            'current': {**_period(monday, 1),
                        'total_high_score': current['total_high_score'],
                        'total_top8': current['total_top8']},
            'previous': {**_period(monday - timedelta(weeks=1), 1),
                         'total_high_score': previous['total_high_score'],
                         'total_top8': previous['total_top8']},
            'rolling': {**_period(monday, 4),
                        'total_high_score': rolling['total_high_score'],
                        'total_top8': rolling['total_top8']},
        },
        'rows': select_feature_share_rows(current, previous, rolling, names),
    }


def accepted_classification(registry, review):
    """Use scoped business evidence, never an unrelated nested digest or completion flag."""
    scope = registry.get('data_admissions', {}).get('formats', {}).get(review['format'], {})
    candidates = [scope.get('initial', {}), *scope.get('weekly_acceptances', [])]
    return [item for item in candidates
            if item.get('kind') in {'owner_accepted_initial_public_scope', 'owner_accepted_full_classification'}
            and item.get('evidence') and item.get('accepted_on')
            and submissions.classification_validity(item, review)['state'] in {'current', 'equivalent'}]


def feature_subject(review, accepted):
    if not accepted:
        raise ValueError('Feature 尚不可审阅：先完成当前赛事与分类版本的完整分类验收。')
    subject = build_top8_subject(ROOT, review['format'], review['week'])
    if (set(review['event_ids']) != set(subject['source_event_ids'])
            or review['classifier']['subject_digest'] != subject['classifier_digest']):
        raise ValueError('Feature 当前赛事或分类与已验收材料不一致。')
    context = load_mtgo_context(ROOT, review['format'], 'landing_generation')
    candidate_path = context.paths['statistics'] / 'landing' / 'review' / f"candidates_{review['week']}.yaml"
    keys = ('source_event_ids', 'classifier_digest', 'selection_policy_digest',
            'machine_fact_digest', 'link_catalog_digest')
    def read_candidate():
        if not candidate_path.is_file():
            return {}
        value = yaml.safe_load(candidate_path.read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    candidate = read_candidate()
    if any(candidate.get(key) != subject.get(key) for key in keys):
        # Existing submitted Web snapshots remain immutable. The generator also
        # preserves any candidate containing manual decisions.
        result = landing_screening.prepare_candidates(ROOT, review['format'],
                            week=review['week'], preserve_existing=True)
        if not result or result.get('review_required'):
            raise ValueError('旧候选包含人工决定，已保留；请按现有提交机制处理受影响材料。')
        candidate = read_candidate()
        if any(candidate.get(key) != subject.get(key) for key in keys):
            raise ValueError('Feature 候选与当前事实不一致，不能提交。')
    tokens = {item['token'] for item in subject['all_top8']}
    evidence = []
    for item in [*candidate.get('new_archetypes', []), *candidate.get('existing_changes', [])]:
        token = f"deck:{item.get('deck_id')}"
        if token in tokens:
            evidence.append({'token': token, 'source_order': len(evidence) + 1,
                             'reasons': item.get('candidate_reasons', [])})
    subject['candidate_evidence'] = evidence
    return subject



def build_scope(args):
    output = args.output.resolve()
    require_private_output(ROOT, output / 'index.html')
    bootstrap = getattr(args, 'name_review_bootstrap', False)
    if not bootstrap and submissions.applies(args.week) and output.exists() and any(output.iterdir()):
        raise ValueError('已提交材料使用新目录保存下一版本，不能覆盖 W38 起的审阅快照。')
    if bootstrap and output.is_relative_to(ROOT):
        raise ValueError('name review bootstrap output must be outside the repository')
    if bootstrap:
        from mtgmeta.mtgo.review_scope import parse_review_scopes
        parse_review_scopes(ROOT, [f'{args.format}={args.week}'], capability='classification', private=True)
    from mtgmeta.classifier_preparation import prepare_repository_facts
    prepare_repository_facts(ROOT, [args.format])
    review = build_mtgo_weekly_review(ROOT, args.format, args.week, name_review_bootstrap=bootstrap)
    source_review = deepcopy(review) if bootstrap else review
    registry = yaml.safe_load((ROOT / 'configs/mtgo_weekly_review_completions.yaml').read_text(encoding='utf-8'))
    accepted = [] if bootstrap else accepted_classification(registry, review)
    include_feature = getattr(args, 'include_feature', False)
    if bootstrap and include_feature:
        raise ValueError('首次分类审阅不能同时包含 Feature。')
    subject, feature_error = None, None
    if include_feature:
        try:
            subject = feature_subject(review, accepted)
            subject['share_table'] = build_feature_share_table(review)
        except (ValueError, AssertionError, OSError, MTGOLandingEditorialError) as exc:
            feature_error = str(exc)
    localization = json.loads(args.localization.read_text(encoding='utf-8'))
    used_names = set()
    for row in review['records']:
        file, locator = row['source_locator'].split('#')
        raw = json.loads((ROOT / file).read_text(encoding='utf-8'))
        player = raw['players'][int(locator.split('/')[-1])]
        assert int(player['final_rank']) == row['rank']
        assert (player.get('player') or player.get('name')) == row['player']
        row['main_deck'] = player['main_deck']
        # A missing zone is unavailable material, not an explicitly empty board.
        if 'sideboard' not in player:
            raise ValueError(f"{file}#{locator}: sideboard material is unavailable")
        row['sideboard'] = player['sideboard']
        row['reference'] = f"{args.week}-{args.format}-{row['event_id']}-{row['rank']:02d}"
        used_names.update(c['name'] for zone in ('main_deck', 'sideboard') for c in row[zone])
    by_key = {(r['event_id'], r['rank']): r for r in review['records']}
    for deck in subject['all_top8'] if subject is not None else []:
        row = by_key[(deck['event_id'], deck['final_rank'])]
        assert row['player'] == deck['player']
        def quantities(cards):
            result = Counter()
            for card in cards:
                result[normalize_legacy_card_name(card['name'])] += int(card['qty'])
            return result
        assert quantities(row['main_deck']) == quantities(deck['main_deck']), (row['reference'], quantities(row['main_deck']), quantities(deck['main_deck']))
        assert quantities(row['sideboard']) == quantities(deck['side_deck']), (row['reference'], quantities(row['sideboard']), quantities(deck['side_deck']))
        deck['reference'] = row['reference']
    data = {'classification': source_review, 'subject': subject,
            'review_stage': 'feature' if subject is not None else 'classification',
            'feature_blocker': feature_error,
            'accepted_evidence': [{'date': x.get('accepted_on'), 'evidence': x.get('evidence')} for x in accepted],
            'localization': {n: localization[n] for n in used_names if n in localization}}
    if bootstrap:
        data['deck_details'] = {f"{r['event_id']}-{r['rank']}": {key: r[key] for key in ('main_deck', 'sideboard', 'reference')} for r in review['records']}
        proposals = getattr(args, 'name_proposals', None)
        data['name_proposals'] = json.loads(proposals.read_text(encoding='utf-8')) if proposals else {}
        data['rule_candidates'] = yaml.safe_load((ROOT / review['classifier']['rules_path']).read_text(encoding='utf-8'))['archetypes']
    reference = getattr(args, 'reference_comparison', None)
    if reference:
        comparison = json.loads(reference.read_text(encoding='utf-8'))
        if comparison['summary']['classifier_digest'] != review['classifier']['subject_digest']:
            raise ValueError('reference comparison and weekly review use different classifier inputs')
        data['reference_comparison'] = comparison
    addendum = getattr(args, 'classification_addendum', None)
    if addendum:
        comparison = json.loads(addendum.read_text(encoding='utf-8'))
        if comparison['summary']['candidate_digest'] != review['classifier']['subject_digest']:
            raise ValueError('classification addendum and weekly review use different classifier inputs')
        data['classification_addendum'] = comparison
    output.mkdir(parents=True, exist_ok=True)
    if not bootstrap and submissions.applies(review['week']):
        data['full_classification_submission'] = submissions.full_classification_packet(review)
        (output / 'full-classification-submission.json').write_text(
            json.dumps(data['full_classification_submission'], ensure_ascii=False, indent=2), encoding='utf-8')
    from mtgmeta.color_review import review_rows
    display = review_rows(source_review['records'], source_review.get('color_reviews', {}))
    from mtgmeta.weekly_suggestions import suggest
    if not bootstrap and subject is None:
        data['suggestions'] = suggest(ROOT, args.format, args.week, review['classifier'], display)
    web_data = dict(data, classification=dict(source_review, records=display))
    payload = json.dumps(web_data, ensure_ascii=False).replace('<', '\\u003c')
    template = Path(__file__).with_name('weekly_review_web.html').read_text(encoding='utf-8')
    if getattr(args, 'multi_scope', False):
        template = template.replace('<nav>', '<nav><a href="../../index.html">返回赛制入口</a>')
    (output / 'index.html').write_text(template.replace('__REVIEW_DATA__', payload), encoding='utf-8')
    (output / 'review-data.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'events': len(review['events']), 'records': len(review['records']),
                      'priority_records': sum(bool(set(r.get('priority_reasons', ())) - {'multiple_matches', 'overridden_matches'}) for r in display),
                      'pending_suggestions': [k for k, v in data.get('suggestions', {}).items() if not v],
                      'top8': len(subject['all_top8']) if subject is not None else None,
                      'candidates': len(subject['candidate_evidence']) if subject is not None else None,
                      'classification_already_accepted': bool(accepted)}, ensure_ascii=False))
    if feature_error:
        # Replace any old Feature snapshot at this URL before reporting the refusal.
        raise FeatureReviewUnavailable(feature_error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scope', action='append', default=[], help='Repeat FORMAT=YYYY-Wnn')
    parser.add_argument('--format')
    parser.add_argument('--week')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--localization', type=Path, required=True)
    parser.add_argument('--include-feature', action='store_true', help='After classification acceptance and statistics refresh, include Feature review')
    parser.add_argument('--name-review-bootstrap', action='store_true', help='Private first classification/name review, without Landing screening')
    parser.add_argument('--name-proposals', type=Path, help='Optional display-only Chinese proposals keyed by taxonomy identity_key')
    parser.add_argument('--reference-comparison', type=Path, help='Private reference comparison with explanations and the same classifier digest')
    parser.add_argument('--classification-addendum', type=Path, help='Private grouped classification additions with the same classifier digest')
    args = parser.parse_args()
    if args.name_proposals and not args.name_review_bootstrap:
        parser.error('--name-proposals requires --name-review-bootstrap')
    if args.reference_comparison and not args.name_review_bootstrap:
        parser.error('--reference-comparison requires --name-review-bootstrap')
    if args.classification_addendum and not args.name_review_bootstrap:
        parser.error('--classification-addendum requires --name-review-bootstrap')
    if args.classification_addendum and args.reference_comparison:
        parser.error('select one private comparison view')
    if not args.scope:
        if not args.format or not args.week:
            parser.error('provide --scope or both --format and --week')
        return build_scope(args)
    if args.format or args.week:
        parser.error('--scope cannot be combined with --format/--week')
    require_private_output(ROOT, args.output.resolve() / 'index.html')
    cards = []
    failed = False
    labels = {'standard': '标准', 'modern': '摩登', 'pauper': '纯铁', 'pioneer': '先驱'}
    for scope in dict.fromkeys(args.scope):
        if not re.fullmatch(r'[a-z][a-z0-9-]*=\d{4}-W\d{2}', scope):
            parser.error(f'invalid scope: {scope}')
        format_id, week = scope.split('=')
        relative = f'{format_id}/{week}'
        try:
            build_scope(argparse.Namespace(format=format_id, week=week, output=args.output/relative, localization=args.localization, multi_scope=True, name_review_bootstrap=args.name_review_bootstrap, name_proposals=args.name_proposals, include_feature=args.include_feature))
            status = f'<a href="{relative}/index.html">打开完整材料 →</a>'
        except FeatureReviewUnavailable as exc:
            failed = True
            status = f'<p>{html.escape(str(exc))}</p><a href="{relative}/index.html">打开当前分类材料 →</a>'
        except (ValueError, KeyError, AssertionError, OSError, MTGOLandingEditorialError) as exc:
            failed = True
            status = f'<p>材料暂不可用：{html.escape(str(exc) or type(exc).__name__)}</p>'
        cards.append(f'<section><h2>{html.escape(labels.get(format_id,format_id))}</h2><p>{week}</p>{status}</section>')
    args.output.mkdir(parents=True, exist_ok=True)
    page = '<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>每周审阅入口</title><style>body{max-width:1050px;margin:40px auto;padding:20px;background:#f3f5f0;color:#183b39;font:16px/1.7 system-ui}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:20px}section{padding:24px;background:white;border:1px solid #d9e3dc;border-radius:12px}a{color:#126b60}</style><h1>每周审阅</h1><p>按赛制和周次查看材料。先完成分类与统计更新，再选 Feature 和写稿；这里不记录实时选择。</p><main>'+''.join(cards)+'</main></html>'
    (args.output/'index.html').write_text(page,encoding='utf-8')
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
