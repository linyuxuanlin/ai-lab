#!/usr/bin/env python3
"""Update reviewed editorial aggregates without storing raw account exports or reader data."""
from argparse import ArgumentParser
from pathlib import Path
import json
import os
import tempfile

from editorial_catalog import day, validate, REASONS
from public_data import strict_json


def apply_update(data, observed_date, publication_ordinal=None, draft_count=None, unavailable_reason=None, report=None, today=None):
    day(observed_date, today)
    if all(v is None for v in (publication_ordinal, draft_count, unavailable_reason, report)):
        raise ValueError('No editorial observation supplied')
    if unavailable_reason is not None and report is not None:
        raise ValueError('A failed attempt cannot also report current audience measures')
    p = data['projects'][0]
    for key, value, field, source in (
        ('publication', publication_ordinal, 'latestEditionOrdinal', 'owner-confirmed'),
        ('draftQueue', draft_count, 'count', 'official-draft-list'),
    ):
        if value is not None:
            old = p[key]
            if observed_date < old['asOfDate'] or (key == 'publication' and value < old[field]):
                raise ValueError('Refusing to replace editorial observation with an older value')
            p[key] = {field: value, 'asOfDate': observed_date, 'source': source}
    audience = p['audience']
    if unavailable_reason is not None or report is not None:
        if observed_date < audience['latestAttempt']['asOfDate']:
            raise ValueError('Refusing an older audience attempt')
        if report is not None:
            if not isinstance(report, dict) or report.get('observedDate') != observed_date:
                raise ValueError('New report observation date must match the attempted date')
            seen = (report.get('startDate'), report.get('endDate'), observed_date)
            audience['observations'] = [r for r in audience['observations'] if
                                        (r['startDate'],r['endDate'],r['observedDate']) != seen] + [report]
            audience['latestAttempt'] = dict(status='reported', asOfDate=observed_date)
        else:
            audience['latestAttempt'] = dict(status='unavailable', asOfDate=observed_date, reason=unavailable_reason)
    return validate(data, today)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--date', required=True, help='Observation date (Asia/Shanghai), YYYY-MM-DD')
    parser.add_argument('--publication-ordinal', type=int, help='Only latest issue number explicitly confirmed published by owner')
    parser.add_argument('--draft-count', type=int, help='Only series count from authorized official draft list')
    parser.add_argument('--audience-unavailable', choices=REASONS.keys())
    parser.add_argument('--aggregate-report', type=Path, help='Reviewed normalized aggregate JSON, never raw account export')
    args = parser.parse_args()
    file = Path(__file__).resolve().parents[1] / 'data/editorial-projects.json'
    before = file.read_bytes()
    data = strict_json(before.decode())
    report = strict_json(args.aggregate_report.read_text()) if args.aggregate_report else None
    updated = apply_update(validate(data), args.date, args.publication_ordinal, args.draft_count, args.audience_unavailable, report)
    output = (json.dumps(updated, ensure_ascii=False, indent=2) + '\n').encode()
    if output == before:
        print('Editorial observations unchanged.')
        return
    # Preserve intended file permissions and avoid exposing incomplete JSON to builds.
    with tempfile.NamedTemporaryFile(dir=file.parent, prefix='.editorial-', delete=False) as tmp:
        try:
            tmp.write(output)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.chmod(tmp.name, file.stat().st_mode & 0o777)
            if file.read_bytes() != before:
                raise ValueError('Editorial observations changed during refresh; retry after review')
            os.replace(tmp.name, file)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    print('Reviewed editorial aggregates updated. Rebuild and test before deploying.')

if __name__ == '__main__':
    main()
