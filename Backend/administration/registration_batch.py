"""Extend existing signed batch preview without replacing transaction orchestration."""
from .bulk_enrollment_repository import OracleEnrollmentBatch
from academics.registration_repository import OracleEligibility, configured_policy
from academics.registration_eligibility import evaluate
from core.exceptions import BusinessRuleError


class PolicyEnrollmentBatch(OracleEnrollmentBatch):
    def snapshot(self,oid,ids,*,lock):
        offering,rows=super().snapshot(oid,ids,lock=lock)
        from academics.registration_extension_repository import queue_blocks_direct
        if offering is None:return offering,rows
        repo=OracleEligibility(); target=repo.target(oid)
        if target is None:raise BusinessRuleError('Offering changed during registration.')
        offering['waitlist_priority']=queue_blocks_direct(oid)
        for row in rows:
            if row['enrollment_status'] is None and row['student_status']=='ACTIVE' and row['account_status']=='ACTIVE' and row['role']=='STUDENT':
                sid=int(row['student_id']);policy=configured_policy(target,sid)
                if policy:row['registration_policy']=evaluate(target,repo.history(sid,target),policy)
        return offering,rows
