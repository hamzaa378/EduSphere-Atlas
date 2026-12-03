"""Disposable staging ONLY: two actual grade service calls with forced rollback.
Requires an unmarked non-quiz component and an active enrollment in the same
staging offering, owned by the selected active instructor. The test attempts
transient grade/audit writes; never run it on operational student records.
Sequences may advance even on rollback. No setup, migrations or cleanup DML.
"""
import argparse,json,os,sys,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

class RollbackFixture(Exception):pass


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--enrollment-id',type=int,required=True);p.add_argument('--component-id',type=int,required=True);p.add_argument('--instructor-user-id',type=int,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-disposable-staging',action='store_true');a=p.parse_args()
    if not a.confirm_disposable_staging or a.report.exists() or not all(0<x<=2147483647 for x in (a.enrollment_id,a.component_id,a.instructor_user_id)):p.error('Disposable staging confirmation and valid fixture IDs required.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings');import django;django.setup()
    from database.connection import fetch_one,oracle_transaction,close_thread_connection,_get_connection
    from database.schema import object_name as t
    from academics.services import GradeService
    from academics.repository import get_component_context,get_enrollment_context,instructor_owns_offering
    from accounts.repository import get_user_by_id,get_instructor_id_by_user_id
    from decimal import Decimal
    checks=[];first_written=threading.Event();second_entered=threading.Event();allow_first_rollback=threading.Event();second_finished=threading.Event()
    def absent():return fetch_one(f'SELECT MARK_ID FROM {t("STUDENT_MARK")} WHERE COMPONENT_ID=? AND ENROLLMENT_ID=?',(a.component_id,a.enrollment_id)) is None
    def record(label,ok):
        checks.append({'check':label,'pass_':bool(ok)})
        if not ok:raise RuntimeError('Fixture check failed.')
    def identity():
        row=fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS U, SYS_CONTEXT('USERENV','CON_NAME') AS PDB FROM DUAL")
        return row and row['u']=='EDUSPHERE_APP' and row['pdb']=='XEPDB1'
    def worker(which,iid,mark):
        try:
            _get_connection().timeout=15
            if not identity():return False
            if which==2:
                if not first_written.wait(20):return False
                second_entered.set()
            try:
                with oracle_transaction():
                    GradeService.record_mark(a.instructor_user_id,'INSTRUCTOR',a.component_id,a.enrollment_id,mark,instructor_id=iid)
                    if which==1:
                        first_written.set()
                        if not allow_first_rollback.wait(10):raise RuntimeError('Controller timeout')
                    raise RollbackFixture()
            except RollbackFixture:return True
        except Exception:return False
        finally:
            if which==2:second_finished.set()
            close_thread_connection()
    try:
        record('application_account',identity())
        c=get_component_context(a.component_id);e=get_enrollment_context(a.enrollment_id);u=get_user_by_id(a.instructor_user_id);iid=get_instructor_id_by_user_id(a.instructor_user_id)
        record('valid_disposable_fixture',bool(c and e and u and iid and c['component_type']!='QUIZ' and c['offering_id']==e['offering_id'] and e['enrollment_status']=='ENROLLED' and u['role']=='INSTRUCTOR' and u['account_status']=='ACTIVE' and instructor_owns_offering(iid,c['offering_id'])))
        record('no_existing_mark',absent());close_thread_connection()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(worker,1,iid,Decimal('0'));second=pool.submit(worker,2,iid,Decimal('0'))
            try:
                record('first_writer_completed_inside_transaction',first_written.wait(20))
                record('second_writer_entered',second_entered.wait(20))
                # Timing observation only. The companion NOWAIT test establishes lock contention directly.
                record('second_not_finished_while_first_held',not second_finished.wait(0.5))
            finally:allow_first_rollback.set()
            record('first_writer_rolled_back',first.result(timeout=30))
            record('second_writer_completed_and_rolled_back',second.result(timeout=30))
        record('no_mark_after_both_rollbacks',absent());status='PASS_ROLLBACK_RACE'
    except Exception:status='REVIEW'
    finally:allow_first_rollback.set();close_thread_connection()
    a.report.write_text(json.dumps({'status':status,'checks':checks,'note':'Transient writes on explicitly disposable staging records; no committed mark intended. Timing observation is not proof of all writer interleavings; sequences can advance.'},indent=2),encoding='utf-8');print(status);return int(status!='PASS_ROLLBACK_RACE')
if __name__=='__main__':sys.exit(main())
