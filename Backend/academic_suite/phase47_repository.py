"""Bound parameters and minimal projections for student services."""
from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all,execute
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError
from .phase47_services import MAX_RECORDS

def enabled():return bool(getattr(settings,'EDU47_HOLDS_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Registration hold management requires verified Migration 30 and explicit activation.')

class OracleStudentServices:
    transaction=staticmethod(oracle_transaction)
    audit=staticmethod(log_activity)
    def profile(self,sid):
        return fetch_one(f'''SELECT s.STUDENT_ID,s.STUDENT_NAME,s.ADMISSION_NO,p.PROGRAM_NAME FROM {t('STUDENT')} s JOIN {t('PROGRAM')} p ON p.PROGRAM_ID=s.PROGRAM_ID WHERE s.STUDENT_ID=?''',(sid,))
    def published(self,sid):
        return fetch_all(f'''SELECT e.ENROLLMENT_ID,e.ENROLLMENT_STATUS,c.COURSE_ID,c.COURSE_CODE,c.COURSE_NAME,c.CREDITS,o.SEMESTER_ID,o.SECTION_CODE,s.SEMESTER_NAME,s.ACADEMIC_YEAR,g.GRADE_CODE,gs.GRADE_POINT,TO_CHAR(g.PUBLISHED_AT,'YYYY-MM-DD HH24:MI:SS') AS PUBLISHED_AT FROM {t('COURSE_GRADE')} g JOIN {t('ENROLLMENT')} e ON e.ENROLLMENT_ID=g.ENROLLMENT_ID JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID JOIN {t('COURSE')} c ON c.COURSE_ID=o.COURSE_ID JOIN {t('SEMESTER')} s ON s.SEMESTER_ID=o.SEMESTER_ID JOIN {t('GRADE_SCALE')} gs ON gs.GRADE_CODE=g.GRADE_CODE WHERE e.STUDENT_ID=? AND g.PUBLISHED_AT<=SYSTIMESTAMP AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') ORDER BY s.SEMESTER_START_DATE,o.SEMESTER_ID,c.COURSE_CODE,e.ENROLLMENT_ID FETCH FIRST {MAX_RECORDS+1} ROWS ONLY''',(sid,))
    def exists(self,sid,term,lock=False):
        # Serialize hold writes with registration paths on semester row.
        return bool(fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?'+(' FOR UPDATE' if lock else ''),(term,)) and fetch_one(f'SELECT STUDENT_ID FROM {t("STUDENT")} WHERE STUDENT_ID=?',(sid,)))
    def hold(self,sid,term):
        return fetch_one(f'SELECT STATUS,CATEGORY,REASON,REVISION FROM {t("EDU47_REG_HOLD")} WHERE STUDENT_ID=? AND SEMESTER_ID=?',(sid,term))
    def save(self,sid,term,active,category,reason,expected,actor):
        state='ACTIVE' if active else 'RELEASED'
        if expected==0:
            n=execute(f'INSERT INTO {t("EDU47_REG_HOLD")} (STUDENT_ID,SEMESTER_ID,STATUS,CATEGORY,REASON,UPDATED_BY,REVISION) VALUES (?,?,?,?,?,?,1)',(sid,term,state,category,reason,actor))
        else:
            n=execute(f'UPDATE {t("EDU47_REG_HOLD")} SET STATUS=?,CATEGORY=?,REASON=?,UPDATED_BY=?,UPDATED_AT=SYSTIMESTAMP,REVISION=REVISION+1 WHERE STUDENT_ID=? AND SEMESTER_ID=? AND REVISION=?',(state,category,reason,actor,sid,term,expected))
        if n!=1:raise BusinessRuleError('Hold write conflict.')

def registration_held(sid,term):
    if not enabled():return False
    row=OracleStudentServices().hold(sid,term)
    if row is None:return False
    if row['status'] not in ('ACTIVE','RELEASED'):raise BusinessRuleError('Invalid registration hold status.')
    return row['status']=='ACTIVE'
