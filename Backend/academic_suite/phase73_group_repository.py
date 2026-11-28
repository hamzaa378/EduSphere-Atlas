from django.conf import settings
from database.query import fetch_one,fetch_all,execute,execute_procedure
from database.connection import oracle_transaction
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError
from assignments.repository import get_assignment,lock_assignment_for_submission,create_submission,get_latest_submission_version
from assignments.submission_content import prepare_submission
from .phase45_repository import one
from .phase68_extensions import dbid

def official_member(aid,sid):
    if not getattr(settings,'EDU73_GRADE_GOVERNANCE_ENABLED',False):return False
    return bool(fetch_one(f'SELECT 1 AS OK FROM {t("EDU15_TEAM_MEMBER")} m JOIN {t("EDU73_OFFICIAL_TEAM")} x ON x.TEAM_ID=m.TEAM_ID WHERE m.ASSIGNMENT_ID=? AND m.STUDENT_ID=?',(aid,sid)))

class OracleGroups:
    transaction=staticmethod(oracle_transaction);audit=staticmethod(log_activity);assignment=staticmethod(get_assignment);lock_assignment=staticmethod(lock_assignment_for_submission);prior_submission=staticmethod(get_latest_submission_version)
    def serialize(self):execute_procedure(t('PR_E73_SERIALIZE'))
    def owns(self,i,oid):return bool(fetch_one(f'SELECT 1 AS OK FROM {t("OFFERING_INSTRUCTOR")} WHERE INSTRUCTOR_ID=? AND OFFERING_ID=?',(i,oid)))
    def access(self,sid,oid,write):
        statuses="'ENROLLED'" if write else "'ENROLLED','COMPLETED'"
        return bool(fetch_one(f'SELECT 1 AS OK FROM {t("ENROLLMENT")} e JOIN {t("STUDENT")} s ON s.STUDENT_ID=e.STUDENT_ID JOIN {t("LMS_USER")} u ON u.USER_ID=s.USER_ID WHERE e.STUDENT_ID=? AND e.OFFERING_ID=? AND e.ENROLLMENT_STATUS IN ({statuses}) AND u.ACCOUNT_STATUS=\'ACTIVE\' AND u.ROLE=\'STUDENT\''+(" AND s.STUDENT_STATUS='ACTIVE'" if write else ''),(sid,oid)))
    def open_offering(self,oid):return bool(fetch_one(f"SELECT 1 AS OK FROM {t('COURSE_OFFERING')} WHERE OFFERING_ID=? AND OFFERING_STATUS='OPEN'",(oid,)))
    def member_exists(self,aid,sid):return bool(fetch_one(f'SELECT 1 AS OK FROM {t("EDU15_TEAM_MEMBER")} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=?',(aid,sid)))
    def team(self,tid):return fetch_one(f'SELECT t.TEAM_ID,t.ASSIGNMENT_ID,t.OFFERING_ID,t.TEAM_NAME,t.TEAM_STATUS FROM {t("EDU15_TEAM")} t JOIN {t("EDU73_OFFICIAL_TEAM")} x ON x.TEAM_ID=t.TEAM_ID WHERE t.TEAM_ID=?',(tid,))
    def groups(self,oid,sid=None):
        sql=f'SELECT t.TEAM_ID,t.ASSIGNMENT_ID,t.TEAM_NAME FROM {t("EDU15_TEAM")} t JOIN {t("EDU73_OFFICIAL_TEAM")} x ON x.TEAM_ID=t.TEAM_ID WHERE t.OFFERING_ID=?'
        params=(oid,)
        if sid is not None:sql+=f' AND EXISTS (SELECT 1 FROM {t("EDU15_TEAM_MEMBER")} m WHERE m.TEAM_ID=t.TEAM_ID AND m.STUDENT_ID=?)';params+=(sid,)
        return fetch_all(sql+' ORDER BY t.TEAM_ID FETCH FIRST 201 ROWS ONLY',params)
    def members(self,tid):return fetch_all(f'SELECT m.STUDENT_ID,s.STUDENT_NAME FROM {t("EDU15_TEAM_MEMBER")} m JOIN {t("STUDENT")} s ON s.STUDENT_ID=m.STUDENT_ID WHERE m.TEAM_ID=? ORDER BY m.STUDENT_ID FETCH FIRST 11 ROWS ONLY',(tid,))
    def revision(self,tid):return fetch_one(f'SELECT REVISION_ID,PROJECT_TEXT FROM {t("EDU15_TEAM_REVISION")} WHERE TEAM_ID=? AND VERSION_NO=1',(tid,))
    def consents(self,tid):return fetch_all(f'SELECT STUDENT_ID,REVISION_ID,SUBMISSION_ID FROM {t("EDU73_GROUP_CONSENT")} WHERE TEAM_ID=? ORDER BY STUDENT_ID FETCH FIRST 11 ROWS ONLY',(tid,))
    def lock_team(self,tid):return fetch_one(f'SELECT TEAM_ID FROM {t("EDU15_TEAM")} WHERE TEAM_ID=? FOR UPDATE NOWAIT',(tid,))
    def create(self,aid,oid,name,members,actor):
        one(f'INSERT INTO {t("EDU15_TEAM")} (OFFERING_ID,ASSIGNMENT_ID,TEAM_NAME,CREATED_BY_USER_ID) VALUES (?,?,?,?)',(oid,aid,name,actor))
        row=fetch_one(f'SELECT TEAM_ID FROM {t("EDU15_TEAM")} WHERE ASSIGNMENT_ID=? AND TEAM_NAME=?',(aid,name));tid=dbid(row['team_id'])
        for sid in members:one(f'INSERT INTO {t("EDU15_TEAM_MEMBER")} (TEAM_ID,ASSIGNMENT_ID,STUDENT_ID,ADDED_BY_USER_ID) VALUES (?,?,?,?)',(tid,aid,sid,actor))
        one(f'INSERT INTO {t("EDU73_OFFICIAL_TEAM")} (TEAM_ID,CREATED_BY) VALUES (?,?)',(tid,actor));return tid
    def insert_revision(self,tid,actor,body):one(f'INSERT INTO {t("EDU15_TEAM_REVISION")} (TEAM_ID,VERSION_NO,AUTHOR_USER_ID,PROJECT_TEXT) VALUES (?,1,?,?)',(tid,actor,body))
    def insert_consent(self,tid,sid,rid,actor):one(f'INSERT INTO {t("EDU73_GROUP_CONSENT")} (TEAM_ID,STUDENT_ID,REVISION_ID,ACTOR_ID) VALUES (?,?,?,?)',(tid,sid,rid,actor))
    def submit(self,aid,sid,body):
        if create_submission(aid,sid,1,prepare_submission('TEXT',body))!=1:raise BusinessRuleError('Group submission insert not confirmed.')
        row=fetch_one(f'SELECT SUBMISSION_ID FROM {t("ASSIGNMENT_SUBMISSION")} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=? AND SUBMISSION_VERSION=1',(aid,sid));return dbid(row['submission_id'])
    def link(self,tid,sid,sub):one(f'UPDATE {t("EDU73_GROUP_CONSENT")} SET SUBMISSION_ID=? WHERE TEAM_ID=? AND STUDENT_ID=? AND SUBMISSION_ID IS NULL',(sub,tid,sid))
