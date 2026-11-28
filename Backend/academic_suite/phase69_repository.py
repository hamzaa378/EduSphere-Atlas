"""Stage32 adapters; all input values bound and identifiers fixed."""
from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all,execute
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError
from .phase43_repository import OracleDeadline
from .phase45_repository import one

def enabled():return bool(getattr(settings,'EDU69_INSTITUTIONAL_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Requires verified Migration32 and explicit institutional activation.')

class OracleExtensions:
    transaction=staticmethod(oracle_transaction);audit=staticmethod(log_activity)
    def context(self,aid,lock=False):return OracleDeadline().row(aid,lock)
    def enrolled(self,sid,oid,lock=False):
        return bool(fetch_one(f"SELECT ENROLLMENT_ID FROM {t('ENROLLMENT')} WHERE STUDENT_ID=? AND OFFERING_ID=? AND ENROLLMENT_STATUS='ENROLLED'"+(' FOR UPDATE' if lock else ''),(sid,oid)))
    def latest(self,aid,sid):
        extra=',GRANT_STATE' if getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False) else ''
        return fetch_one(f'''SELECT REVISION,TO_CHAR(DUE_DATE,'YYYY-MM-DD"T"HH24:MI:SS.FF6') AS DUE_LOCAL,REASON{extra} FROM {t('EDU68_EXTENSION')} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=? ORDER BY REVISION DESC FETCH FIRST 1 ROW ONLY''',(aid,sid))
    def extension_history(self,aid,sid):
        extra=',GRANT_STATE' if getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False) else ''
        return fetch_all(f'''SELECT REVISION,TO_CHAR(DUE_DATE,'YYYY-MM-DD"T"HH24:MI:SS.FF6') AS DUE_LOCAL,REASON,APPROVED_BY,TO_CHAR(APPROVED_AT,'YYYY-MM-DD HH24:MI:SS') AS APPROVED_AT{extra} FROM {t('EDU68_EXTENSION')} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=? ORDER BY REVISION FETCH FIRST 101 ROWS ONLY''',(aid,sid))
    def insert(self,aid,sid,rev,due,reason,actor):
        one(f'''INSERT INTO {t('EDU68_EXTENSION')} (ASSIGNMENT_ID,STUDENT_ID,REVISION,DUE_DATE,REASON,APPROVED_BY) VALUES (?,?,?,TO_TIMESTAMP(?,'YYYY-MM-DD"T"HH24:MI:SS.FF6'),?,?)''',(aid,sid,rev,due,reason,actor))

    def has_submissions(self,aid,sid):
        return bool(fetch_one(f'SELECT SUBMISSION_ID FROM {t("ASSIGNMENT_SUBMISSION")} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=? FETCH FIRST 1 ROW ONLY',(aid,sid)))
    def insert_revocation(self,aid,sid,rev,due,reason,actor):
        one(f"INSERT INTO {t('EDU68_EXTENSION')} (ASSIGNMENT_ID,STUDENT_ID,REVISION,DUE_DATE,REASON,APPROVED_BY,GRANT_STATE) VALUES (?,?,?,TO_TIMESTAMP(?,'YYYY-MM-DD\"T\"HH24:MI:SS.FF6'),?,?,'REVOKED')",(aid,sid,rev,due,reason,actor))

class OraclePolicies:
    transaction=staticmethod(oracle_transaction);audit=staticmethod(log_activity)
    def program(self,pid,lock=False):return fetch_one(f'SELECT PROGRAM_ID FROM {t("PROGRAM")} WHERE PROGRAM_ID=?'+(' FOR UPDATE' if lock else ''),(pid,))
    def latest_policy(self,pid):return fetch_one(f'SELECT REVISION,REPEAT_POLICY,PASS_POINT,TARGET_CREDITS,REQUIRED_COUNT,REASON FROM {t("EDU69_POLICY")} WHERE PROGRAM_ID=? ORDER BY REVISION DESC FETCH FIRST 1 ROW ONLY',(pid,))
    def policy_revision(self,pid,rev):
        return fetch_one(f'SELECT REVISION,REPEAT_POLICY,PASS_POINT,TARGET_CREDITS,REQUIRED_COUNT,REASON FROM {t("EDU69_POLICY")} WHERE PROGRAM_ID=? AND REVISION=?',(pid,rev))
    def policy_history(self,pid,before=None):
        sql=f'''SELECT REVISION,REPEAT_POLICY,PASS_POINT,TARGET_CREDITS,REQUIRED_COUNT,REASON,APPROVED_BY,TO_CHAR(APPROVED_AT,'YYYY-MM-DD HH24:MI:SS') AS APPROVED_AT FROM {t('EDU69_POLICY')} WHERE PROGRAM_ID=?'''
        params=(pid,)
        if before is not None:sql+=' AND REVISION<?';params+=(before,)
        return fetch_all(sql+' ORDER BY REVISION DESC FETCH FIRST 31 ROWS ONLY',params)
    def requirements(self,pid,rev):return fetch_all(f'''SELECT c.COURSE_ID,c.PROGRAM_ID,c.COURSE_CODE,c.COURSE_NAME FROM {t('EDU69_REQUIRED')} r JOIN {t('COURSE')} c ON c.COURSE_ID=r.COURSE_ID WHERE r.PROGRAM_ID=? AND r.REVISION=? ORDER BY c.COURSE_ID FETCH FIRST 101 ROWS ONLY''',(pid,rev))
    def valid_courses(self,pid,ids):
        if not ids:return True
        rows=fetch_all(f'SELECT COURSE_ID FROM {t("COURSE")} WHERE PROGRAM_ID=? AND COURSE_ID IN ({",".join("?" for _ in ids)}) FOR UPDATE',(pid,*ids))
        return {r['course_id'] for r in rows}==set(ids)
    def student_program(self,sid):
        r=fetch_one(f'SELECT PROGRAM_ID FROM {t("STUDENT")} WHERE STUDENT_ID=?',(sid,));return r['program_id'] if r else None
    def insert_policy(self,pid,rev,mode,point,credits,reason,actor,ids):
        one(f'INSERT INTO {t("EDU69_POLICY")} (PROGRAM_ID,REVISION,REPEAT_POLICY,PASS_POINT,TARGET_CREDITS,REQUIRED_COUNT,REASON,APPROVED_BY) VALUES (?,?,?,?,?,?,?,?)',(pid,rev,mode,point,credits,len(ids),reason,actor))
        for cid in ids:one(f'INSERT INTO {t("EDU69_REQUIRED")} (PROGRAM_ID,REVISION,COURSE_ID) VALUES (?,?,?)',(pid,rev,cid))

def student_deadlines(rows,sid):
    if not enabled() or not rows:return rows
    from .phase68_extensions import effective_due,dbid
    # At most 500 assignments per class request; one bounded SQL query.
    if len(rows)>500:raise BusinessRuleError('Assignment inventory exceeds 500; select an assessment component.')
    ids=[dbid(r['assignment_id']) for r in rows]
    from .phase75_deadlines import grant_aggregate
    agg=grant_aggregate(getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False))
    grants=fetch_all(f'SELECT ASSIGNMENT_ID,{agg} AS EXTENDED_DUE FROM {t("EDU68_EXTENSION")} WHERE STUDENT_ID=? AND ASSIGNMENT_ID IN ({",".join("?" for _ in ids)}) GROUP BY ASSIGNMENT_ID',(sid,*ids))
    by={dbid(r['assignment_id']):r['extended_due'] for r in grants}
    return [{**r,'class_due_date':r['due_date'],'due_date':effective_due(r['due_date'],by.get(dbid(r['assignment_id']))),'individual_extension':effective_due(r['due_date'],by.get(dbid(r['assignment_id'])))!=r['due_date']} for r in rows]
