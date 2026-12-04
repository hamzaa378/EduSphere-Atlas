"""Read-only Oracle metadata audit. Explicit separate owner/app credentials; no DDL/DML."""
import argparse,json,os,sys
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Backend'))
from core.rc3g2_database import grant_contract,grant_drift,fk_index_coverage,source_plan

def grouped(rows):
    result=defaultdict(list)
    for table,name,column,*meta in rows:result[(table,name,*meta)].append(column)
    return result

def audit(cur,mode,root=ROOT):
    def rows(sql):cur.execute(sql);return [tuple(r) for r in cur.fetchall()]
    identity=rows("SELECT SYS_CONTEXT('USERENV','SESSION_USER'),SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL")
    expected='EDUSPHERE_OWNER' if mode=='owner' else 'EDUSPHERE_APP'
    if identity!=[(expected,'XEPDB1')]:raise ValueError('Incorrect session identity')
    if mode=='app':
        privileges=[r[0] for r in rows('SELECT PRIVILEGE FROM SESSION_PRIVS ORDER BY PRIVILEGE')]
        roles=[r[0] for r in rows('SELECT ROLE FROM SESSION_ROLES ORDER BY ROLE')]
        return {'status':'REVIEW' if set(privileges)!={'CREATE SESSION'} or roles else 'SESSION_BASELINE_MATCH','session_privileges':privileges,'enabled_roles':roles,'note':'Session scope only; owner grant audit is separate.'}
    plan=source_plan(root)
    tables={r[0] for r in rows('SELECT TABLE_NAME FROM USER_TABLES')}
    expected_tables=set(plan['baseline_tables']); collision=sorted(set(plan['candidate_objects'])&{r[0] for r in rows('SELECT OBJECT_NAME FROM USER_OBJECTS')})
    invalid=rows("SELECT OBJECT_TYPE,OBJECT_NAME FROM USER_OBJECTS WHERE STATUS='INVALID' ORDER BY OBJECT_TYPE,OBJECT_NAME")
    constraints=rows("SELECT TABLE_NAME,CONSTRAINT_NAME FROM USER_CONSTRAINTS WHERE STATUS<>'ENABLED' OR VALIDATED<>'VALIDATED' ORDER BY TABLE_NAME,CONSTRAINT_NAME")
    triggers=rows("SELECT TRIGGER_NAME FROM USER_TRIGGERS WHERE STATUS<>'ENABLED' ORDER BY TRIGGER_NAME")
    drift=grant_drift(grant_contract((root/'Database/install.sql').read_text(encoding='utf-8-sig')),rows('SELECT GRANTEE,TABLE_NAME,PRIVILEGE,GRANTABLE FROM USER_TAB_PRIVS_MADE'),rows('SELECT GRANTEE,TABLE_NAME,COLUMN_NAME,PRIVILEGE,GRANTABLE FROM USER_COL_PRIVS_MADE'))
    fks=grouped(rows("SELECT C.TABLE_NAME,C.CONSTRAINT_NAME,K.COLUMN_NAME FROM USER_CONSTRAINTS C JOIN USER_CONS_COLUMNS K ON K.CONSTRAINT_NAME=C.CONSTRAINT_NAME AND K.TABLE_NAME=C.TABLE_NAME WHERE C.CONSTRAINT_TYPE='R' AND C.STATUS='ENABLED' ORDER BY C.TABLE_NAME,C.CONSTRAINT_NAME,K.POSITION"))
    idx=grouped(rows('SELECT I.TABLE_NAME,I.INDEX_NAME,K.COLUMN_NAME,I.STATUS,I.VISIBILITY,I.INDEX_TYPE,I.PARTITIONED FROM USER_INDEXES I JOIN USER_IND_COLUMNS K ON K.INDEX_NAME=I.INDEX_NAME AND K.TABLE_NAME=I.TABLE_NAME ORDER BY I.TABLE_NAME,I.INDEX_NAME,K.COLUMN_POSITION'))
    coverage=fk_index_coverage([(t,n,c) for (t,n),c in fks.items()],[(t,n,c,*m) for (t,n,*m),c in idx.items()])
    missing=sorted(expected_tables-tables);extra=sorted(tables-expected_tables)
    review=bool(missing or extra or collision or invalid or constraints or triggers or drift['status']=='REVIEW')
    return {'status':'REVIEW' if review else 'BASELINE_METADATA_MATCH','missing_tables':missing,'extra_tables':extra,'candidate_object_collisions':collision,'invalid_objects':invalid,'constraints_requiring_review':constraints,'disabled_triggers':triggers,'grant_drift':drift,'fk_index_coverage':coverage,'index_review_count':sum(r['status']=='REVIEW_INDEX' for r in coverage),'activation_approved':False,'note':'Index coverage is advisory, not an execution plan. Source grants are not a least-privilege certification.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=['owner','app'],required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-read-only',action='store_true');a=p.parse_args()
    if not a.confirm_read_only or a.report.exists():p.error('Explicit read-only confirmation and fresh report required')
    result={'status':'INCOMPLETE','activation_approved':False}
    conn=None;cur=None
    try:
        import pyodbc
        dsn=os.environ['RC3G2_AUDIT_CONNECTION_STRING'];conn=pyodbc.connect(dsn,autocommit=False,timeout=5);conn.timeout=30;cur=conn.cursor()
        cur.execute('SET TRANSACTION READ ONLY')
        result=audit(cur,a.mode)
    except Exception:result['note']='Read-only audit failed; inspect private local configuration. No credentials recorded.'
    finally:
        try:
            if cur is not None:cur.close()
            if conn is not None:conn.rollback()
        except Exception:result={'status':'INCOMPLETE','note':'Session cleanup failed','activation_approved':False}
        finally:
            if conn is not None:
                try:conn.close()
                except Exception:result={'status':'INCOMPLETE','note':'Session close failed','activation_approved':False}
    with a.report.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(result['status']);return int(result['status'] not in {'BASELINE_METADATA_MATCH','SESSION_BASELINE_MATCH'})
if __name__=='__main__':sys.exit(main())
