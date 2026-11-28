from django.conf import settings
from database.query import fetch_all
from database.schema import object_name as t
from .phase45_repository import OracleAcademic,one
from core.exceptions import BusinessRuleError

def enabled():return bool(getattr(settings,'EDU67_PERSISTENCE_ENABLED',False)) and bool(getattr(settings,'EDU45_ACADEMIC_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Persistent research evidence requires approved Migration 31 and explicit activation.')
class OracleEvidence(OracleAcademic):
    def evidence(self,sid,term,num):
        return fetch_all(f'''SELECT VERSION_NO,BODY,STATUS,FEEDBACK,TO_CHAR(SUBMITTED_AT,'YYYY-MM-DD HH24:MI:SS') AS SUBMITTED_AT,TO_CHAR(REVIEWED_AT,'YYYY-MM-DD HH24:MI:SS') AS REVIEWED_AT FROM {t('EDU67_EVIDENCE')} WHERE STUDENT_ID=? AND SEMESTER_ID=? AND MILESTONE_NO=? ORDER BY VERSION_NO FETCH FIRST 21 ROWS ONLY''',(sid,term,num))
    def insert_evidence(self,sid,term,num,v,body,actor):
        one(f'INSERT INTO {t("EDU67_EVIDENCE")} (STUDENT_ID,SEMESTER_ID,MILESTONE_NO,VERSION_NO,BODY,SUBMITTED_BY) VALUES (?,?,?,?,?,?)',(sid,term,num,v,body,actor))
    def review_evidence(self,sid,term,num,v,status,feedback,actor):
        one(f"UPDATE {t('EDU67_EVIDENCE')} SET STATUS=?,FEEDBACK=?,REVIEWED_BY=?,REVIEWED_AT=SYSTIMESTAMP WHERE STUDENT_ID=? AND SEMESTER_ID=? AND MILESTONE_NO=? AND VERSION_NO=? AND STATUS='SUBMITTED'",(status,feedback,actor,sid,term,num,v))
    def bump(self,sid,term,rev):
        one(f"UPDATE {t('EDU45_PROJECT')} SET REVISION=REVISION+1 WHERE STUDENT_ID=? AND SEMESTER_ID=? AND REVISION=? AND STATUS='ACTIVE'",(sid,term,rev))
