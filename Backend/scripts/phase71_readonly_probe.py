"""Stage32 native SELECT verification; no data contents, credential or mutation output."""
import os,sys,re,traceback
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from django.conf import settings
    from database.connection import close_thread_connection
    from database.query import fetch_one
    from database.schema import object_name as t
    from accounts.oracle_identity import oracle_identity
    from academic_suite.phase69_repository import OracleExtensions,OraclePolicies
    from insights.services import schedule,practice_recommendations
    from insights.phase64_productivity import historical_tasks
    try:
        who=fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS WHO FROM DUAL")
        if not who or who['who']!='EDUSPHERE_APP' or not settings.EDU69_INSTITUTIONAL_ENABLED:raise RuntimeError('Expected Stage32 application context')
        row=fetch_one(f'''SELECT s.STUDENT_ID FROM {t('STUDENT')} s JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID WHERE u.ACCOUNT_STATUS='ACTIVE' AND u.ROLE='STUDENT' AND EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e WHERE e.STUDENT_ID=s.STUDENT_ID AND e.ENROLLMENT_STATUS='ENROLLED') ORDER BY s.STUDENT_ID FETCH FIRST 1 ROW ONLY''')
        if not row:
            print('NOT EXERCISED: no active enrolled student; changed SQL needs fixture.');return 1
        p=SimpleNamespace(role='STUDENT',student_id=oracle_identity(row['student_id']))
        schedule(p);practice_recommendations(p);historical_tasks(p,90,'ALL',extensions_enabled=True,revocations_enabled=bool(getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False)))
        OracleExtensions().extension_history(0,0);OraclePolicies().policy_history(0);OraclePolicies().policy_history(0,100)
        print('PASS: Phase71 effective deadline SQL; no individual grant fixture or HTTP/write acceptance claimed.');return 0
    except Exception as exc:
        print('REVIEW: Phase71 read-only probe:',type(exc).__name__)
        for e in (exc,exc.__cause__):
            if e is not None:
                print('Oracle codes:',re.findall(r'ORA-\d{5}',str(e)))
                for f in traceback.extract_tb(e.__traceback__):print(Path(f.filename).name,f.lineno,f.name)
        return 1
    finally:close_thread_connection()
if __name__=='__main__':sys.exit(main())
