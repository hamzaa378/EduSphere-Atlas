"""Read-only operational health rules, deliberately independent of Django/Oracle.

An app-user view of ALL_TABLES/ALL_OBJECTS is not an owner-level audit: the
report must always say *visible* objects, and leave backup status unverified.
"""
EXPECTED_TABLES = 56
PHASE15_TABLES = frozenset({
    'EDU15_POST', 'EDU15_STUDY_ITEM', 'EDU15_TEAM',
    'EDU15_TEAM_MEMBER', 'EDU15_TEAM_REVISION', 'EDU15_TEAM_EVENT',
})

def classify_snapshot(table_count, invalid_count, visible_phase15, *, extension=False, queue_visible=False, academic=False, academic_visible=False, holds=False, holds_visible=False):
    expected=62 if holds else 61 if academic else 57 if extension else EXPECTED_TABLES
    count = int(table_count)
    invalid = int(invalid_count)
    found = {str(n).upper() for n in visible_phase15}
    missing = sorted(PHASE15_TABLES - found)
    checks = [
        {'name': 'Visible application tables', 'value': count,
         'status': 'PASS' if count == expected and (not (extension or academic) or queue_visible) and (not academic or academic_visible) and (not holds or (extension and academic and holds_visible)) else 'REVIEW',
         'detail': 'Migration 24–26 use 56 owner tables; enabled Migration 27 uses 57; enabled Migration 28 uses 61; enabled Migration 30 uses 62. Table count alone cannot confirm schema or replace owner audit.'},
        {'name': 'Visible invalid objects', 'value': invalid,
         'status': 'PASS' if invalid == 0 else 'REVIEW',
         'detail': 'App-user visible objects only, not an owner-level compilation audit'},
        {'name': 'Phase 15 table visibility', 'value': len(found & PHASE15_TABLES),
         'status': 'PASS' if not missing else 'REVIEW',
         'detail': 'All six collaboration tables visible' if not missing else 'Missing visibility: ' + ', '.join(missing)},
    ]
    return {'status': 'PASS' if all(c['status'] == 'PASS' for c in checks) else 'REVIEW',
            'checks': checks, 'expected_tables': expected,
            'limitations': 'Read-only application-user visibility. Backup/restore, owner-level invalid-object checks and full browser tests are not verified.'}
