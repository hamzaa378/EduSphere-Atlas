"""Admin-only read-only operational summary. Never returns credentials or individual records."""
from datetime import datetime, timezone
from django.conf import settings
from database.connection import connection_statistics
from database.query import fetch_one, fetch_all
from .operations_policy import classify_snapshot
from .phase75_schema import visible_schema


def _count(sql, params=()):
    row = fetch_one(sql, params)
    if not row:
        raise RuntimeError('No metadata returned')
    return int(next(iter(row.values())))


def snapshot():
    schema = settings.ORACLE_SCHEMA
    # One table inventory query, independent of feature activation.
    names = fetch_all('SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER=?', (schema,))
    names = {row['table_name'] for row in names}
    invalid_count = _count("SELECT COUNT(*) AS N FROM ALL_OBJECTS WHERE OWNER=? AND STATUS='INVALID'", (schema,))
    flags = {'registration':bool(getattr(settings,'EDU41_REGISTRATION_ENABLED',False)),
             'academic':bool(getattr(settings,'EDU45_ACADEMIC_ENABLED',False)),
             'holds':bool(getattr(settings,'EDU47_HOLDS_ENABLED',False)), 'persistence':bool(getattr(settings,'EDU67_PERSISTENCE_ENABLED',False)), 'institutional':bool(getattr(settings,'EDU69_INSTITUTIONAL_ENABLED',False)), 'grade_governance':bool(getattr(settings,'EDU73_GRADE_GOVERNANCE_ENABLED',False)),'final_workflows':bool(getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False))}
    visibility = visible_schema(names, flags)
    result = classify_snapshot(len(names), invalid_count, names)
    result['checks'][0] = {'name':'Visible application table inventory','value':len(names),
                           'status':visibility['status'],'detail':visibility['note']}
    result['status'] = 'PASS' if all(c['status']=='PASS' for c in result['checks']) else 'REVIEW'
    result['expected_tables'] = len(names) if visibility['visible_stage']!='Unknown' else None
    result['schema_visibility'] = visibility
    # Count aggregates only. These do not expose student identities or answers.
    counts = {}
    for name in ('QUIZ_ATTEMPT', 'ASSIGNMENT_SUBMISSION', 'STUDENT_MARK',
                 'EDU15_POST', 'EDU15_STUDY_ITEM', 'EDU15_TEAM', 'EDU15_TEAM_REVISION'):
        # Source-controlled whitelist: never interpolate a user-supplied SQL name.
        try:
            counts[name.lower()] = _count(f'SELECT COUNT(*) AS N FROM {schema}.{name}')
        except Exception:
            counts[name.lower()] = None  # absent privilege or table; do not leak SQL error
    result['record_counts'] = counts
    result['runtime_configuration'] = {
        'standard_judge_enabled': bool(settings.QUIZ_JUDGE_ENABLED),
        'teaching_libraries_enabled': bool(getattr(settings, 'QUIZ_JUDGE_LIBRARIES_ENABLED', False)),
        'data_science_enabled': bool(getattr(settings, 'QUIZ_JUDGE_DATA_SCIENCE_ENABLED', False)),
        'runtime_note': 'Configuration flags only; image builds, runtime health and package imports are NOT checked by this endpoint.',
    }
    result['connection_statistics'] = connection_statistics()
    result['checked_at_utc'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    return result
