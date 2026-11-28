"""Native SQL smoke test, no login, write, identifiers or report contents printed."""
import os,sys,json
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django
    django.setup()
    from database.connection import close_thread_connection
    from database.query import fetch_one
    from database.schema import object_name as t
    from insights.phase64_productivity import resource_library,historical_tasks,student_directory
    from learning.services import notifications
    probes={}
    try:
        who=fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS WHO FROM DUAL")
        if not who or who['who'].upper()!='EDUSPHERE_APP':
            print('REVIEW: expected application account; no report probes performed.');return 1
        for role in ('STUDENT','INSTRUCTOR','ADMIN'):
            row=fetch_one(f'''SELECT u.USER_ID,s.STUDENT_ID,i.INSTRUCTOR_ID FROM {t('LMS_USER')} u
                LEFT JOIN {t('STUDENT')} s ON s.USER_ID=u.USER_ID LEFT JOIN {t('INSTRUCTOR')} i ON i.USER_ID=u.USER_ID
                WHERE u.ROLE=? AND u.ACCOUNT_STATUS='ACTIVE' ORDER BY u.USER_ID FETCH FIRST 1 ROW ONLY''',(role,))
            if not row:
                probes[role]={'status':'NOT_EXERCISED','reason':'No active account for role'};continue
            principal=SimpleNamespace(role=role,**row)
            resource_library(principal);resource_library(principal,'sample','PDF')
            notifications(principal,search='sample');notifications(principal,unread_only=True,kind='MODULE')
            if role=='ADMIN':
                student_directory(principal);student_directory(principal,'sample',1)
            if role=='STUDENT':
                historical_tasks(principal);historical_tasks(principal,365,'QUIZ','NO_SUBMISSION_RECORDED',30)
            probes[role]={'status':'PASS'}
        print(json.dumps(probes,indent=2))
        if any(p['status']!='PASS' for p in probes.values()):return 1
        print('PASS: Phase64 native read-only report SQL. No browser, HTTP authentication or DML acceptance.');return 0
    finally:close_thread_connection()

if __name__=='__main__':
    try:sys.exit(main())
    except Exception:
        print('REVIEW: report probe failed. Inspect local configuration or SQL privately; diagnostic text withheld.');sys.exit(1)
