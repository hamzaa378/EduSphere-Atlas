"""Read-only application account privilege inventory; no grant/revoke or DML.
Findings are advisory until compared with a reviewed effective grant baseline.
"""
import argparse,json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def classify(system,roles,objects,columns):
    findings=[]
    for privilege in system:
        if privilege!='CREATE SESSION':findings.append({'kind':'SYSTEM_PRIVILEGE_REVIEW','privilege':privilege})
    for role in roles:findings.append({'kind':'ENABLED_ROLE_REVIEW','role':role})
    for owner,name,privilege,grantable in objects:
        if grantable=='YES':findings.append({'kind':'GRANT_OPTION_REVIEW','owner':owner,'object':name,'privilege':privilege})
        if name in ('ACTIVITY_LOG','COURSE_GRADE','STUDENT_MARK','LMS_USER') and privilege in ('DELETE','UPDATE','INSERT'):
            findings.append({'kind':'SENSITIVE_DIRECT_DML_REVIEW','owner':owner,'object':name,'privilege':privilege})
    for owner,name,column,privilege,grantable in columns:
        if grantable=='YES':findings.append({'kind':'COLUMN_GRANT_OPTION_REVIEW','owner':owner,'object':name,'column':column,'privilege':privilege})
    return findings


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-read-only',action='store_true');a=p.parse_args()
    if a.report.exists() or not a.confirm_read_only:p.error('Fresh output path and read-only confirmation required.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings');import django;django.setup()
    from django.conf import settings
    from database.connection import oracle_connection,close_thread_connection
    try:
        with oracle_connection() as conn:
            cur=conn.cursor();conn.timeout=15
            def rows(sql,params=()):cur.execute(sql,params);return [list(map(str,row)) for row in cur.fetchall()]
            try:
                identity=rows("SELECT SYS_CONTEXT('USERENV','SESSION_USER'), SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL")[0]
                if identity[0]!='EDUSPHERE_APP' or identity[1]!='XEPDB1':raise RuntimeError('Wrong app account or PDB.')
                system=[r[0] for r in rows('SELECT PRIVILEGE FROM SESSION_PRIVS ORDER BY PRIVILEGE')]
                roles=[r[0] for r in rows('SELECT ROLE FROM SESSION_ROLES ORDER BY ROLE')]
                objects=rows('SELECT OWNER,TABLE_NAME,PRIVILEGE,GRANTABLE FROM USER_TAB_PRIVS_RECD WHERE OWNER=? ORDER BY TABLE_NAME,PRIVILEGE',(settings.ORACLE_SCHEMA,))
                columns=rows('SELECT OWNER,TABLE_NAME,COLUMN_NAME,PRIVILEGE,GRANTABLE FROM USER_COL_PRIVS_RECD WHERE OWNER=? ORDER BY TABLE_NAME,COLUMN_NAME,PRIVILEGE',(settings.ORACLE_SCHEMA,))
                findings=classify(system,roles,objects,columns)
                data={'status':'REVIEW_REQUIRED' if findings else 'INVENTORY_COMPLETE','identity':identity,'session_privileges':system,'session_roles':roles,'direct_owner_object_grants':objects,'direct_owner_column_grants':columns,'findings':findings,'note':'Does not enumerate every PUBLIC or inherited object grant or prove least privilege. No changes made.'}
            finally:cur.close()
    except Exception:data={'status':'INCOMPLETE','note':'Read-only audit failed; inspect local private configuration.'}
    finally:close_thread_connection()
    a.report.write_text(json.dumps(data,indent=2),encoding='utf-8');print(data['status']);return int(data['status']!='INVENTORY_COMPLETE')
if __name__=='__main__':sys.exit(main())
