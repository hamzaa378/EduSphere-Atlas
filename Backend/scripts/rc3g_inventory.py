"""Read-only baseline/candidate inventory. Never applies DDL or approves activation."""
import argparse,json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-read-only',action='store_true');a=p.parse_args()
    if not a.confirm_read_only or a.report.exists():p.error('Explicit read-only approval and fresh report required.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    result={'status':'INCOMPLETE','activation_approved':False}
    try:
        import django;django.setup()
        from django.conf import settings
        from core.rc3g_schema import baseline_tables,inspect_inventory,FLAGS,SEQUENCES
        from database.connection import oracle_connection,close_thread_connection
        try:
            with oracle_connection() as conn:
                cur=conn.cursor()
                try:
                    cur.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER'),SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL")
                    identity=tuple(cur.fetchone())
                    if identity!=('EDUSPHERE_APP','XEPDB1') or settings.ORACLE_SCHEMA!='EDUSPHERE_OWNER':raise ValueError('Unexpected database identity')
                    cur.execute('SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER=?',(settings.ORACLE_SCHEMA,));names={r[0] for r in cur.fetchall()}
                    cur.execute('SELECT SEQUENCE_NAME FROM ALL_SEQUENCES WHERE SEQUENCE_OWNER=?',(settings.ORACLE_SCHEMA,));seq={r[0] for r in cur.fetchall()}
                    result=inspect_inventory(baseline_tables(),names,{f:getattr(settings,f,False) for f in FLAGS})
                    result['visible_candidate_sequences']=sorted(seq&SEQUENCES)
                    result['status']='PASS_BASELINE_READ_ONLY' if result['safe_baseline'] and not seq&SEQUENCES else 'REVIEW_REQUIRED'
                finally:cur.close()
        finally:close_thread_connection()
    except Exception:result={'status':'INCOMPLETE','activation_approved':False,'note':'Local read-only inventory failed. Inspect private configuration.'}
    with a.report.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
    print(result['status']);return int(result['status']!='PASS_BASELINE_READ_ONLY')
if __name__=='__main__':sys.exit(main())
