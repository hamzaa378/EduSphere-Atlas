"""Pure, read-only policies for a proposed term transition.

No data access or SQL in this module. Never writes enrollment or official marks.
"""
from collections import defaultdict
import re

ACTIVE = frozenset({'PLANNED', 'OPEN'})
MAX_OFFERINGS = 1500


def _positive_id(value, name):
    if isinstance(value, bool) or not re.fullmatch(r'[0-9]+', str(value)) or not 0 < int(value) <= 2_147_483_647:
        raise ValueError(f'{name} must be a positive integer.')
    return int(value)


def _interval(row):
    day = str(row.get('slot_day') or '').upper()
    start = str(row.get('start_time') or '')
    end = str(row.get('end_time') or '')
    if day not in ('MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY') or not all(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', v) for v in (start,end)) or start >= end:
        return None
    return (day, start, end)


def analyze_offerings(rows):
    """Return bounded actionable warnings about one set of admin-visible offerings."""
    if len(rows) > MAX_OFFERINGS:
        raise ValueError('Too many offerings to preview safely.')
    findings = []
    by_term = defaultdict(list)
    for o in rows:
        by_term[int(o['semester_id'])].append(o)
        if str(o.get('offering_status') or '').upper() not in ACTIVE:
            continue
        oid = int(o['offering_id'])
        capacity = int(o.get('capacity') or 0)
        enrolled = int(o.get('enrolled_count') or 0) + int(o.get('completed_count') or 0)
        if capacity > 0 and enrolled > capacity:
            findings.append({'kind': 'OVER_CAPACITY', 'offering_ids': [oid], 'detail': f'{enrolled} occupied; capacity {capacity}'})
        if not o.get('instructor_ids'):
            findings.append({'kind': 'NO_INSTRUCTOR', 'offering_ids': [oid], 'detail': 'No instructor assigned'})
        if not _interval(o):
            findings.append({'kind': 'INCOMPLETE_SLOT', 'offering_ids': [oid], 'detail': 'Day and two ordered times are required to detect clashes'})
    for items in by_term.values():
        ordered = sorted((r for r in items if str(r.get('offering_status') or '').upper() in ACTIVE), key=lambda r: int(r['offering_id']))
        for i, left in enumerate(ordered):
            first = _interval(left)
            if not first:
                continue
            for right in ordered[i+1:]:
                second = _interval(right)
                if not second or first[0] != second[0] or first[1] >= second[2] or second[1] >= first[2]:
                    continue
                shared = sorted(set(int(v) for v in left.get('instructor_ids', [])) & set(int(v) for v in right.get('instructor_ids', [])))
                same_section = (int(left['course_id']) == int(right['course_id']) and
                                str(left.get('section_code') or '').upper() == str(right.get('section_code') or '').upper())
                if shared or same_section:
                    kind = 'INSTRUCTOR_CLASH' if shared else 'SECTION_CLASH'
                    findings.append({'kind': kind,
                                     'offering_ids': [int(left['offering_id']), int(right['offering_id'])],
                                     'detail': ('Instructor IDs: ' + ', '.join(map(str, shared))) if shared else 'Same course section overlaps'})
    return sorted(findings, key=lambda x: (min(x['offering_ids']), x['kind']))


def rollover_preview(rows, source_id, target_id):
    """Generate a *proposal*, never a write instruction, from existing offerings."""
    source_id = _positive_id(source_id, 'Source semester')
    target_id = _positive_id(target_id, 'Target semester')
    if source_id == target_id:
        raise ValueError('Source and target semesters must differ.')
    sources = sorted((o for o in rows if int(o['semester_id']) == source_id and str(o.get('offering_status') or '').upper() != 'CANCELLED'),
                     key=lambda x: (str(x.get('course_code') or ''), str(x.get('section_code') or ''), int(x['offering_id'])))
    targets = [o for o in rows if int(o['semester_id']) == target_id]
    proposed = []
    for o in sources:
        duplicate = [t for t in targets if int(t['course_id']) == int(o['course_id']) and
                     str(t.get('section_code') or '').upper() == str(o.get('section_code') or '').upper()]
        proposed.append({
            'source_offering_id': int(o['offering_id']),
            'course_id': int(o['course_id']),
            'course_code': str(o.get('course_code') or ''),
            'course_name': str(o.get('course_name') or ''),
            'section_code': str(o.get('section_code') or ''),
            'slot_day': o.get('slot_day'), 'start_time': o.get('start_time'), 'end_time': o.get('end_time'),
            'capacity': int(o.get('capacity') or 0),
            'target_semester_id': target_id,
            'proposed_status': 'PLANNED',
            'review_status': 'ALREADY_PRESENT' if duplicate else ('NEEDS_SCHEDULE' if not _interval(o) else 'REVIEW'),
            'matching_target_ids': [int(t['offering_id']) for t in duplicate],
            'instructor_ids_for_review': list(o.get('instructor_ids', [])),
            'note': 'Instructor assignments, enrollment and graded content are never copied automatically.',
        })
    return proposed
