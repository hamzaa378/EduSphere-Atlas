"""Read-only app-account probes; no writes or fixture generation."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from database.query import fetch_one
    from database.schema import object_name as t
    from database.connection import close_thread_connection
    from academic_suite.phase75_repository import OracleFinal
    from academic_suite.phase69_repository import OracleExtensions,student_deadlines
    from academic_suite.phase68_extensions import dbid
    from academic_suite.phase43_repository import submission_context
    from academic_suite.phase75_deadlines import grant_aggregate
    try:
        if fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS U FROM DUAL")['u']!='EDUSPHERE_APP':raise RuntimeError('Wrong user')
        r=OracleFinal();r.snapshots(1,1);r.snapshot(1,1,1);r.case_rows(1);r.attachment(1,1,1,1);r.attachment(1,1,1,1,True)
        x=OracleExtensions();x.latest(1,1);x.extension_history(1,1);x.has_submissions(1,1)
        fetch_one(f'SELECT {grant_aggregate(True)} AS DUE FROM {t("EDU68_EXTENSION")} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=?',(1,1))
        submission_context(1,1)
        print('PASS: Phase75 native read-only SQL projections. No DML, BLOB round-trip or trigger acceptance.');return 0
    except Exception as e:print('REVIEW: Phase75 native SQL gate:',type(e).__name__);return 1
    finally:close_thread_connection()
if __name__=='__main__':sys.exit(main())
