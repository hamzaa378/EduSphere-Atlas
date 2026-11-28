from database.query import fetch_one,fetch_all,execute,execute_procedure
from database.schema import object_name as t
from .phase69_repository import OraclePolicies
from .phase47_repository import OracleStudentServices
from .phase45_repository import one
from core.exceptions import NotFoundError

class OracleCertification(OraclePolicies,OracleStudentServices):
    def serialize(self):execute_procedure(t('PR_E73_SERIALIZE'))
    def student(self,sid):return fetch_one(f'SELECT STUDENT_ID,PROGRAM_ID,BATCH FROM {t("STUDENT")} WHERE STUDENT_ID=?',(sid,))
    def lock_student_and_program(self,sid):
        row=fetch_one(f'SELECT PROGRAM_ID FROM {t("STUDENT")} WHERE STUDENT_ID=? FOR UPDATE NOWAIT',(sid,))
        if not row:raise NotFoundError('Student not found.')
        if not fetch_one(f'SELECT PROGRAM_ID FROM {t("PROGRAM")} WHERE PROGRAM_ID=? FOR UPDATE NOWAIT',(row['program_id'],)):raise NotFoundError('Program not found.')
    def cohort(self,pid,batch):return fetch_one(f'SELECT REVISION,POLICY_REVISION,REASON FROM {t("EDU73_COHORT")} WHERE PROGRAM_ID=? AND BATCH=? ORDER BY REVISION DESC FETCH FIRST 1 ROW ONLY',(pid,batch))
    def insert_cohort(self,pid,batch,rev,policy,actor,reason):one(f'INSERT INTO {t("EDU73_COHORT")} (PROGRAM_ID,BATCH,REVISION,POLICY_REVISION,ACTOR_ID,REASON) VALUES (?,?,?,?,?,?)',(pid,batch,rev,policy,actor,reason))
    def enrollment_readiness(self,sid):
        return fetch_all(f"""SELECT e.ENROLLMENT_ID,e.ENROLLMENT_STATUS,g.GRADE_CODE AS PUBLISHED_GRADE,
        NVL((SELECT l.LOCK_STATE FROM {t('EDU73_GRADE_LOCK')} l WHERE l.SEMESTER_ID=o.SEMESTER_ID AND l.REVISION=(SELECT MAX(x.REVISION) FROM {t('EDU73_GRADE_LOCK')} x WHERE x.SEMESTER_ID=o.SEMESTER_ID)),'UNLOCKED') AS LOCK_STATE
        FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID LEFT JOIN {t('COURSE_GRADE')} g ON g.ENROLLMENT_ID=e.ENROLLMENT_ID AND g.PUBLISHED_AT<=SYSTIMESTAMP WHERE e.STUDENT_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED','WAITLISTED') ORDER BY e.ENROLLMENT_ID FETCH FIRST 1001 ROWS ONLY""",(sid,))
    def active_hold_count(self,sid):
        r=fetch_one(f"SELECT COUNT(*) AS N FROM {t('EDU47_REG_HOLD')} WHERE STUDENT_ID=? AND STATUS='ACTIVE'",(sid,));return int(r['n'])
    def waiting(self,sid):
        return int(fetch_one(f'SELECT COUNT(*) AS N FROM {t("EDU41_WAITLIST")} WHERE STUDENT_ID=?',(sid,))['n'])
    def latest_certificate(self,sid):return fetch_one(f"SELECT REVISION,CERT_STATE,SNAPSHOT_JSON,SNAPSHOT_SHA256,ACTOR_ID,REASON,TO_CHAR(ISSUED_AT,'YYYY-MM-DD HH24:MI:SS') AS ISSUED_AT FROM {t('EDU73_CERTIFICATE')} WHERE STUDENT_ID=? ORDER BY REVISION DESC FETCH FIRST 1 ROW ONLY",(sid,))
    def insert_certificate(self,sid,rev,state,raw,digest,actor,reason):
        # ASCII canonical JSON in <=2000-byte bound pieces avoids implicit 4KB
        # VARCHAR2 conversion. Native ODBC CLOB behavior is still an acceptance gate.
        parts=[raw[i:i+2000] for i in range(0,len(raw),2000)]
        expr='||'.join('TO_CLOB(?)' for _ in parts)
        one(f'INSERT INTO {t("EDU73_CERTIFICATE")} (STUDENT_ID,REVISION,CERT_STATE,SNAPSHOT_JSON,SNAPSHOT_SHA256,ACTOR_ID,REASON) VALUES (?,?,?,{expr},?,?,?)',(sid,rev,state,*parts,digest,actor,reason))
