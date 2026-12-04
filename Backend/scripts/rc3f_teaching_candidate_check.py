"""Read-only preflight for disposable Oracle staging with RC3-F candidates.
Never applies DDL, changes configuration, or proves CLOB writes/concurrency.
"""
import argparse,json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--confirm-disposable-staging',required=True,action='store_true');ap.add_argument('--report',required=True,type=Path);args=ap.parse_args()
    if args.report.exists():ap.error('Choose a fresh report path.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from django.conf import settings
    from database.query import fetch_one,fetch_all
    from database.schema import object_name
    from database.connection import close_thread_connection
    from administration.phase75_schema import BASE,NEW
    specs={'RC3F_TEACHING_ITEM':('OFFERING_ID','KIND','TITLE','REVISION','PAYLOAD','PAYLOAD_SHA256','ACTOR_USER_ID','CREATED_AT'),'RC3F_COURSE_SUPPORT':('OFFERING_ID','STUDENT_ID','TUTORIAL_GROUP','IS_ASSISTANT','REVISION','ACTOR_USER_ID')}
    report={'status':'REVIEW','candidate_only':True,'checks':{},'native_write_acceptance':'NOT_RUN','activation':'NOT_PERFORMED'}
    try:
        report['checks']['app_identity']=fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS USERNAME FROM DUAL")['username']=='EDUSPHERE_APP'
        report['checks']['flags_disabled']=not (settings.RC3F_TEACHING_LIBRARY_ENABLED or settings.RC3F_COURSE_SUPPORT_ENABLED)
        names={r['table_name'] for r in fetch_all('SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER=?',(settings.ORACLE_SCHEMA,))}
        # Accept only baseline plus the two candidates for this isolated rehearsal.
        report['checks']['exact_inventory']=names==BASE|NEW|set(specs)
        for name,columns in specs.items():
            try:fetch_all(f'SELECT {",".join(columns)} FROM {object_name(name)} WHERE 1=0');report['checks'][name]=True
            except Exception:report['checks'][name]=False
        if all(report['checks'].values()):report['status']='PASS_CANDIDATE_READ_ONLY'
    finally:close_thread_connection()
    with args.report.open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(report['status']);return 0 if report['status']=='PASS_CANDIDATE_READ_ONLY' else 1

if __name__=='__main__':sys.exit(main())
