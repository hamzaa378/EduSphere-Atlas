"""Read-only candidate schema preflight for a disposable Oracle staging database.
Does not activate the feature, apply DDL, upload a file or certify runtime acceptance.
"""
import argparse, json, os, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-disposable-staging',action='store_true',required=True)
    p.add_argument('--report',type=Path,required=True)
    args=p.parse_args()
    if args.report.exists():p.error('Choose a fresh report path.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from django.conf import settings
    from database.query import fetch_all,fetch_one
    from database.schema import object_name
    from database.connection import close_thread_connection
    from administration.phase75_schema import BASE,NEW
    projections={'RC3A_RESOURCE':('RESOURCE_ID','OFFERING_ID','MODULE_ID','TITLE','FOLDER_LABEL','TAG_LABEL','STATUS','PUBLISH_AT','CURRENT_VERSION','CREATED_BY_USER_ID','CREATED_AT'),
                 'RC3A_RESOURCE_VERSION':('RESOURCE_ID','VERSION_NO','FILE_NAME','BYTE_COUNT','SHA256_HEX','FILE_BYTES','CREATED_BY_USER_ID','CREATED_AT')}
    report={'status':'REVIEW','candidate_only':True,'checks':{},'native_write_acceptance':'NOT_RUN','activation':'NOT_PERFORMED'}
    try:
        identity=fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS USERNAME FROM DUAL")
        report['checks']['application_identity']=identity['username']=='EDUSPHERE_APP'
        report['checks']['feature_disabled']=not settings.RC3A_RESOURCE_LIBRARY_ENABLED
        names={x['table_name'] for x in fetch_all('SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER=?',(settings.ORACLE_SCHEMA,))}
        report['checks']['exact_candidate_inventory']=names==BASE|NEW|set(projections)
        for t,cols in projections.items():
            try:fetch_all(f'SELECT {",".join(cols)} FROM {object_name(t)} WHERE 1=0');report['checks'][t]=True
            except Exception:report['checks'][t]=False
        seq=fetch_one('SELECT COUNT(*) AS N FROM ALL_SEQUENCES WHERE SEQUENCE_OWNER=? AND SEQUENCE_NAME=?',(settings.ORACLE_SCHEMA,'RC3A_RESOURCE_SEQ'))
        report['checks']['sequence_visible']=int(seq['n'])==1
        if all(report['checks'].values()):report['status']='PASS_CANDIDATE_READ_ONLY'
    finally:
        close_thread_connection()
    with args.report.open('x',encoding='utf-8') as out:json.dump(report,out,indent=2)
    print(report['status']);return 0 if report['status']=='PASS_CANDIDATE_READ_ONLY' else 1

if __name__=='__main__':sys.exit(main())
