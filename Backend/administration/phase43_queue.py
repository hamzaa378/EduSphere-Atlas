"""Bounded FIFO seat allocation in one transaction, never skip an ineligible head."""
from academics.registration_eligibility import require_role,ident
from academics.registration_extension import check_student,MAX_QUEUE
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError

def allocate(user,oid,payload,repo,policy):
    require_role(user,'ADMIN');actor=ident(user.user_id);oid=ident(oid)
    if not isinstance(payload,dict) or set(payload)!={'expected_head_ticket','maximum','confirm'} or payload['confirm'] is not True:raise ValidationError('Confirm queue head and maximum.')
    head=ident(payload['expected_head_ticket']);maximum=payload['maximum']
    if type(maximum) is not int or not 1<=maximum<=20:raise ValidationError('Maximum must be 1–20.')
    with repo.transaction():
        target=repo.target(oid,lock=True)
        if target is None:raise NotFoundError('Offering not found.')
        rows=repo.queue(oid)
        if len(rows)>MAX_QUEUE:raise BusinessRuleError('Queue exceeds safe limit.')
        if not rows or int(rows[0]['ticket_id'])!=head:raise BusinessRuleError('Queue head changed. Reload.')
        promoted=[]; blocked=False
        for row in rows[:maximum]:
            if int(target['occupied'])+len(promoted)>=int(target['capacity']):break
            sid=int(row['student_id']);ticket=int(row['ticket_id'])
            try:check_student(repo,sid,target,policy)
            except BusinessRuleError:
                blocked=True;break
            repo.enroll(sid,oid);repo.remove(oid,sid)
            repo.audit(actor,'ENROLLMENT_CREATED',f'FIFO allocation student {sid}, offering {oid}, ticket {ticket}')
            promoted.append(ticket)
        return {'offering_id':oid,'promoted_ticket_ids':promoted,'promoted_count':len(promoted),'waiting_count':len(rows)-len(promoted),'blocked_head':blocked}
