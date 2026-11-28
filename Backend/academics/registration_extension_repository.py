from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all,execute,execute_procedure
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError
from .registration_repository import OracleEligibility
from .registration_extension import MAX_QUEUE,persistent_policy


def enabled():return bool(getattr(settings,'EDU41_REGISTRATION_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Phase 41 registration extension is not enabled; Migration 27 required.')

class OracleRegistrationExtension(OracleEligibility):
    transaction=staticmethod(oracle_transaction)
    audit=staticmethod(log_activity)
    def queue_priority(self,oid):return queue_blocks_direct(oid)
    def lock_bundle(self,ids):
        # Lock all parents in ID order before the shared semester lock.
        terms=set()
        for oid in ids:
            row=fetch_one(f'SELECT SEMESTER_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,))
            if row is None:raise BusinessRuleError("Offering changed.")
            terms.add(int(row["semester_id"]))
        if len(terms)!=1:raise BusinessRuleError("Bundle must use one semester.")
        fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=? FOR UPDATE',(next(iter(terms)),))
    def policy_row(self,term,*,lock):
        return fetch_one(f'SELECT EDU41_POLICY_JSON AS POLICY_JSON, REGISTRATION_REVISION AS REVISION FROM {t("SEMESTER")} WHERE SEMESTER_ID=?'+(' FOR UPDATE' if lock else ''),(term,))
    def set_policy(self,term,text,expected):
        if execute(f'UPDATE {t("SEMESTER")} SET EDU41_POLICY_JSON=?,REGISTRATION_REVISION=REGISTRATION_REVISION+1 WHERE SEMESTER_ID=? AND REGISTRATION_REVISION=?',(text,term,expected))!=1:raise BusinessRuleError('Policy write conflict.')
    def validate_references(self,raw):
        courses=set()
        for key,value in raw.get('courses',{}).items():
            courses.add(int(key));courses.update(int(k) for k in value.get('prerequisites',{}));courses.update(value.get('corequisites',[]))
        for name,col,ids in [('COURSE','COURSE_ID',courses),('PROGRAM','PROGRAM_ID',set(map(int,raw.get('program_credit_limits',{}))))]:
            ids=sorted(ids)
            for i in range(0,len(ids),500):
                chunk=ids[i:i+500];marks=','.join('?' for _ in chunk)
                found=fetch_all(f'SELECT {col} FROM {t(name)} WHERE {col} IN ({marks})',tuple(chunk))
                if len(found)!=len(chunk):raise BusinessRuleError('Unknown course or program in policy.')
    def queue(self,oid):
        # Legacy WAITLISTED enrollment rows have no safe FIFO mapping. Never
        # allocate a newer ticket ahead of them or silently delete academic rows.
        if legacy_waitlist_exists(oid):raise BusinessRuleError('Legacy waitlist requires administrator reconciliation before queue operation.')
        return fetch_all(f'SELECT TICKET_ID,STUDENT_ID FROM {t("EDU41_WAITLIST")} WHERE OFFERING_ID=? ORDER BY TICKET_ID FETCH FIRST {MAX_QUEUE+1} ROWS ONLY',(oid,))
    def join(self,oid,sid):execute(f'INSERT INTO {t("EDU41_WAITLIST")} (OFFERING_ID,STUDENT_ID,JOINED_AT) VALUES (?,?,SYS_EXTRACT_UTC(SYSTIMESTAMP))',(oid,sid))
    def remove(self,oid,sid):
        if execute(f'DELETE FROM {t("EDU41_WAITLIST")} WHERE OFFERING_ID=? AND STUDENT_ID=?',(oid,sid))!=1:raise BusinessRuleError('Queue changed.')
    def enroll(self,sid,oid):execute_procedure(t('PR_ENROLL_STUDENT'),(sid,oid))

def db_policy(target,sid):
    if not enabled():return None
    repo=OracleRegistrationExtension();row=repo.policy_row(int(target['semester_id']),lock=False)
    if row is None:raise BusinessRuleError('Semester policy missing.')
    if row['policy_json'] is None:return None
    student=repo.student(sid) if sid is not None else None
    return persistent_policy(int(target['semester_id']),row['policy_json'],target,student['program_id'] if student else None)

def queue_blocks_direct(oid):
    if not enabled():return False
    return legacy_waitlist_exists(oid) or bool(fetch_one(f'SELECT TICKET_ID FROM {t("EDU41_WAITLIST")} WHERE OFFERING_ID=? FETCH FIRST 1 ROW ONLY',(oid,)))

def legacy_waitlist_exists(oid):
    return bool(fetch_one(f"SELECT ENROLLMENT_ID FROM {t('ENROLLMENT')} WHERE OFFERING_ID=? AND ENROLLMENT_STATUS='WAITLISTED' FETCH FIRST 1 ROW ONLY",(oid,)))
