"""Administrator-only access to persisted institutional revision histories."""
from academics.registration_eligibility import ident,require_role,decimal_value
from core.exceptions import BusinessRuleError,NotFoundError
from .phase68_extensions import dbid,state
from .phase43_policy import local_timestamp


def extension_history(user,aid,sid,repo):
    require_role(user,'ADMIN');aid,sid=ident(aid),ident(sid)
    with repo.transaction():
        current,_=state(user,aid,sid,repo,True)
        rows=repo.extension_history(aid,sid)
        if len(rows)>100 or len(rows)!=current['revision']:raise BusinessRuleError('Inconsistent extension history.')
        items=[]
        for expected,row in enumerate(rows,1):
            revision=dbid(row['revision'])
            if revision!=expected:raise BusinessRuleError('Inconsistent extension revision sequence.')
            local_timestamp(row['due_local'])
            items.append({'revision':revision,'grant_state':row.get('grant_state','GRANTED'),**{k:row[k] for k in ('due_local','reason','approved_at')},'approved_by':dbid(row['approved_by'])})
        return {'assignment_id':aid,'student_id':sid,'items':items,'current_revision':current['revision'],'effective_due_local':current['effective_due_local']}


def policy_history(user,pid,repo,before=None):
    require_role(user,'ADMIN');pid=ident(pid)
    if before is not None:before=ident(before)
    if not repo.program(pid):raise NotFoundError('Program not found.')
    rows=repo.policy_history(pid,before)
    if len(rows)>31:raise BusinessRuleError('Policy history exceeds page limit.')
    items=[];previous=before or 1001
    for row in rows:
        revision=dbid(row['revision'])
        if not 0<revision<previous or revision>1000:raise BusinessRuleError('Invalid policy revision ordering.')
        previous=revision
        count=decimal_value(row['required_count'],100)
        if count!=int(count) or row['repeat_policy'] not in ('REVIEW','HIGHEST_GRADE'):raise BusinessRuleError('Invalid policy history record.')
        point=decimal_value(row['pass_point'],10);credits=decimal_value(row['target_credits'],1000)
        if not point or not credits:raise BusinessRuleError('Invalid policy history thresholds.')
        items.append({'revision':revision,'repeat_policy':row['repeat_policy'],'pass_point':str(point),'target_credits':str(credits),'required_count':int(count),'reason':row['reason'],'approved_by':dbid(row['approved_by']),'approved_at':row['approved_at']})
    return {'program_id':pid,'items':items[:30],'next_before_revision':items[29]['revision'] if len(items)>30 else None,'note':'Historical policy values; current course metadata is not a historical curriculum snapshot.'}
