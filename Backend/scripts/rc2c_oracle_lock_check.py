"""Staging-only two-session row-lock/rollback acceptance; no DML or DDL.
Checks the lock primitive used by grading, not actual mark/publication races.
"""
import argparse,json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--enrollment-id',type=int,required=True);p.add_argument('--assignment-id',type=int,required=True);p.add_argument('--user-id',type=int,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-staging-lock',action='store_true');a=p.parse_args()
    if not a.confirm_staging_lock or not all(1<=x<=2147483647 for x in (a.enrollment_id,a.assignment_id,a.user_id)):p.error('Explicit staging confirmation and positive enrollment ID required.')
    if a.report.exists():p.error('Choose a new report path.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    import pyodbc
    from database.connection import _connection_string
    from database.schema import object_name as t
    from database.errors import extract_ora_code
    connections=[]; checks=[]
    def lock(conn,table,column,value):
        c=conn.cursor()
        try:
            c.execute(f'SELECT {column} FROM {t(table)} WHERE {column}=? FOR UPDATE NOWAIT',(value,))
            return c.fetchone() is not None
        finally:c.close()
    def identity(conn):
        c=conn.cursor()
        try:
            c.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER'),SYS_CONTEXT('USERENV','SID') FROM DUAL")
            row=c.fetchone();return str(row[0]).upper(),str(row[1])
        finally:c.close()
    def record(name,ok):
        checks.append({'check':name,'pass':bool(ok)})
        if not ok:raise RuntimeError('Acceptance failed.')
    try:
        for _ in range(2):
            conn=pyodbc.connect(_connection_string(),autocommit=False,timeout=5);connections.append(conn);conn.timeout=10
        first,second=connections
        i,j=identity(first),identity(second)
        record('two_distinct_application_sessions',i[0]==j[0]=='EDUSPHERE_APP' and i[1]!=j[1]);first.rollback();second.rollback()
        for table,column,value in [('ENROLLMENT','ENROLLMENT_ID',a.enrollment_id),('ASSIGNMENT','ASSIGNMENT_ID',a.assignment_id),('LMS_USER','USER_ID',a.user_id)]:
            record(table+'_first_acquires',lock(first,table,column,value))
            blocked=False
            try:lock(second,table,column,value)
            except pyodbc.Error as exc:blocked=extract_ora_code(exc)==54
            record(table+'_second_conflicts_nowait',blocked)
            second.rollback();first.rollback()
            record(table+'_second_acquires_after_rollback',lock(second,table,column,value));second.rollback()
    except Exception:
        status='REVIEW'
    else:status='PASS_LOCK_PRIMITIVE'
    finally:
        for conn in connections:
            try:conn.rollback()
            except Exception:status='REVIEW'
            try:conn.close()
            except Exception:status='REVIEW'
    a.report.write_text(json.dumps({'status':status,'checks':checks,'note':'No marks or account records modified; actual grade publication, amendment, concurrent writer and password-reset transactions remain separate.'},indent=2),encoding='utf-8');print(status);return int(status!='PASS_LOCK_PRIMITIVE')
if __name__=='__main__':sys.exit(main())
