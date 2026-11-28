"""Oracle adapters for the Stage34 persistent workflows."""
from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all,execute_procedure
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError
from .phase45_repository import one
from .phase67_repository import OracleEvidence
from .phase73_repository import OracleGrades
from .phase73_grades import lock_info
from .phase63_repository import program_rows

def enabled():return bool(getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False)) and bool(getattr(settings,'EDU73_GRADE_GOVERNANCE_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Requires Migration34 and explicit activation.')
class OracleFinal(OracleEvidence):
    transaction=staticmethod(oracle_transaction);audit=staticmethod(log_activity);program_rows=staticmethod(program_rows)
    def serialize(self):execute_procedure(t('PR_E73_SERIALIZE'))
    def lock_state(self,user,term):return lock_info(user,term,OracleGrades())
    def program_exists(self,pid):return bool(fetch_one(f'SELECT PROGRAM_ID FROM {t("PROGRAM")} WHERE PROGRAM_ID=?',(pid,)))
    def term_exists(self,term):return bool(fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?',(term,)))
    def lock_program(self,pid):return bool(fetch_one(f'SELECT PROGRAM_ID FROM {t("PROGRAM")} WHERE PROGRAM_ID=? FOR UPDATE NOWAIT',(pid,)))
    def snapshots(self,pid,term):return fetch_all(f"SELECT REVISION,PROGRAM_REVISION,LOCK_REVISION,SNAPSHOT_SHA256,REASON,TO_CHAR(CREATED_AT,'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT FROM {t('EDU75_OUTCOME_SNAPSHOT')} WHERE PROGRAM_ID=? AND SEMESTER_ID=? ORDER BY REVISION FETCH FIRST 101 ROWS ONLY",(pid,term))
    def snapshot(self,pid,term,rev):return fetch_one(f'SELECT SNAPSHOT_JSON,SNAPSHOT_SHA256 FROM {t("EDU75_OUTCOME_SNAPSHOT")} WHERE PROGRAM_ID=? AND SEMESTER_ID=? AND REVISION=?',(pid,term,rev))
    def insert_snapshot(self,pid,term,rev,pr,lr,raw,digest,actor,reason):
        parts=[raw[i:i+2000] for i in range(0,len(raw),2000)];expr='||'.join('TO_CLOB(?)' for _ in parts)
        one(f'INSERT INTO {t("EDU75_OUTCOME_SNAPSHOT")} (PROGRAM_ID,SEMESTER_ID,REVISION,PROGRAM_REVISION,LOCK_REVISION,SNAPSHOT_JSON,SNAPSHOT_SHA256,ACTOR_ID,REASON) VALUES (?,?,?,?,?,{expr},?,?,?)',(pid,term,rev,pr,lr,*parts,digest,actor,reason))
    def enrollment(self,eid,lock=False):return fetch_one(f'SELECT ENROLLMENT_ID,OFFERING_ID,STUDENT_ID,ENROLLMENT_STATUS FROM {t("ENROLLMENT")} WHERE ENROLLMENT_ID=?'+(' FOR UPDATE NOWAIT' if lock else ''),(eid,))
    def case_rows(self,eid):return fetch_all(f"SELECT REVISION,CASE_STATE,NOTE,ACTOR_ID,TO_CHAR(CREATED_AT,'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT FROM {t('EDU75_ATTENDANCE_CASE')} WHERE ENROLLMENT_ID=? ORDER BY REVISION FETCH FIRST 101 ROWS ONLY",(eid,))
    def insert_case(self,eid,rev,state,note,actor):one(f'INSERT INTO {t("EDU75_ATTENDANCE_CASE")} (ENROLLMENT_ID,REVISION,CASE_STATE,NOTE,ACTOR_ID) VALUES (?,?,?,?,?)',(eid,rev,state,note,actor))
    def attachment(self,sid,term,num,ver,body=False):return fetch_one(f"SELECT SIZE_BYTES,FILE_SHA256,TO_CHAR(CREATED_AT,'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT"+(',FILE_DATA' if body else '')+f' FROM {t("EDU75_RESEARCH_FILE")} WHERE STUDENT_ID=? AND SEMESTER_ID=? AND MILESTONE_NO=? AND VERSION_NO=?',(sid,term,num,ver))
    def insert_attachment(self,sid,term,num,ver,body,digest,actor):one(f'INSERT INTO {t("EDU75_RESEARCH_FILE")} (STUDENT_ID,SEMESTER_ID,MILESTONE_NO,VERSION_NO,FILE_DATA,SIZE_BYTES,FILE_SHA256,ACTOR_ID) VALUES (?,?,?,?,?,?,?,?)',(sid,term,num,ver,body,len(body),digest,actor))
