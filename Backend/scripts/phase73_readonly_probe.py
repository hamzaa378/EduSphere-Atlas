"""SELECT-only probe. Does not test new DML, trigger enforcement or concurrency."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from database.query import fetch_one
    from database.schema import object_name as t
    from database.connection import close_thread_connection
    from academic_suite.phase73_repository import OracleGrades
    from academic_suite.phase73_cert_repository import OracleCertification
    from academic_suite.phase73_grades import lock_info,publication_preview
    from types import SimpleNamespace
    from accounts.oracle_identity import oracle_identity
    user=SimpleNamespace(role='ADMIN',is_authenticated=True,user_id=1)
    repo=OracleGrades();results={}
    try:
        term=fetch_one(f'SELECT MIN(SEMESTER_ID) AS ID FROM {t("SEMESTER")}')
        eid=fetch_one(f'SELECT MIN(ENROLLMENT_ID) AS ID FROM {t("ENROLLMENT")}')
        if term and term['id'] is not None:lock_info(user,oracle_identity(term['id']),repo);results['lock_state']='PASS'
        else:results['lock_state']='NOT_EXERCISED'
        if eid and eid['id'] is not None:publication_preview(user,oracle_identity(eid['id']),repo);results['publication_preview']='PASS'
        else:results['publication_preview']='NOT_EXERCISED'
        cert=OracleCertification()
        student=fetch_one(f'SELECT MIN(STUDENT_ID) AS ID FROM {t("STUDENT")}')
        if student and student['id'] is not None:
            sid=oracle_identity(student['id']);cert.student(sid);cert.latest_certificate(sid);cert.enrollment_readiness(sid);cert.active_hold_count(sid);cert.waiting(sid);results['certificate_sql']='PASS'
        else:results['certificate_sql']='NOT_EXERCISED'
        print(results);print('PASS: Phase73 read-only projection gate. No grade writes or trigger acceptance.');return 0
    except Exception as exc:
        print('REVIEW: Phase73 native projection failed:',type(exc).__name__);return 1
    finally:close_thread_connection()
if __name__=='__main__':sys.exit(main())
