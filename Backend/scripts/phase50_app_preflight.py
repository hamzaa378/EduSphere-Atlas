"""Run with the application's existing private environment; SELECT only."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', type=int, choices=range(26,35), default=26)
    args = parser.parse_args()
    try:
        os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
        import django
        django.setup()
        from django.conf import settings
        from administration.phase75_schema import assess
        from database.connection import oracle_connection, close_thread_connection
        from database.schema import object_name
        flags = {'registration':settings.EDU41_REGISTRATION_ENABLED,
                 'academic':settings.EDU45_ACADEMIC_ENABLED,
                 'holds':settings.EDU47_HOLDS_ENABLED,'persistence':settings.EDU67_PERSISTENCE_ENABLED,'institutional':settings.EDU69_INSTITUTIONAL_ENABLED,'grade_governance':settings.EDU73_GRADE_GOVERNANCE_ENABLED,'final_workflows':settings.EDU75_FINAL_WORKFLOWS_ENABLED}
        try:
            with oracle_connection() as conn:
                cursor = conn.cursor()
                try:
                    # All checks are SELECTs. Do not run as the owner.
                    cursor.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER') FROM DUAL")
                    if cursor.fetchone()[0].upper() != 'EDUSPHERE_APP':
                        print('REVIEW: expected EDUSPHERE_APP session; no further checks performed.')
                        return 1
                    cursor.execute('SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER=?', (settings.ORACLE_SCHEMA,))
                    names = [row[0] for row in cursor.fetchall()]
                    cursor.execute("SELECT COUNT(*) FROM ALL_OBJECTS WHERE OWNER=? AND STATUS='INVALID'", (settings.ORACLE_SCHEMA,))
                    invalid = int(cursor.fetchone()[0])
                    def probe(table, columns):
                        cursor.execute('SELECT '+','.join(columns)+' FROM '+object_name(table)+' WHERE 1=0')
                        cursor.fetchall()
                    report = assess(args.stage, names, invalid, flags, probe)
                finally:
                    cursor.close()
        finally:
            close_thread_connection()
        print(json.dumps(report, indent=2))
        if report['status'] != 'PASS':
            return 1
        print('PASS: PHASE50_APP_ACCOUNT_READ_ONLY')
        return 0
    except Exception:
        # Do not print connection strings, credentials or driver text.
        print('REVIEW: application-account connection or metadata check failed. Inspect local configuration privately.')
        return 1

if __name__ == '__main__':
    sys.exit(main())
