"""Exercise stage32 read-only SQL with impossible keys; no private records printed."""
import os,sys,re,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from academic_suite.phase69_repository import OracleExtensions,OraclePolicies,student_deadlines
    from academic_suite.phase43_repository import submission_context
    from database.connection import close_thread_connection
    from datetime import datetime
    try:
        e=OracleExtensions();p=OraclePolicies()
        e.context(0);e.enrolled(0,0);e.latest(0,0);p.program(0);p.latest_policy(0);p.requirements(0,0);p.student_program(0)
        student_deadlines([{'assignment_id':2147483647,'due_date':datetime(2000,1,1)}],0)
        submission_context(0,0)
        print('PASS: Phase69 native read-only SQL probes; no DML acceptance.')
        return 0
    except Exception as exc:
        print('REVIEW: Phase69 probe failed:',type(exc).__name__)
        for e in (exc,exc.__cause__):
            if e is not None:
                print('Oracle codes:',re.findall(r'ORA-\d{5}',str(e)))
                for f in traceback.extract_tb(e.__traceback__):print(Path(f.filename).name,f.lineno,f.name)
        return 1
    finally:close_thread_connection()
if __name__=='__main__':sys.exit(main())
