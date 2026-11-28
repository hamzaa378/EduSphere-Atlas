"""Stage34 revocation; only before any submission and before the class deadline."""
from academics.registration_eligibility import ident,require_role
from core.exceptions import BusinessRuleError
from .phase45_policy import exact,confirm
from .phase73_grades import reason_value
from .phase68_extensions import state
from .phase43_policy import local_timestamp

def revoke(user,aid,sid,payload,repo):
    require_role(user,'ADMIN');aid,sid=map(ident,(aid,sid));exact(payload,'confirm expected_revision reason');expected=confirm(payload);reason=reason_value(payload['reason'])
    with repo.transaction():
        old,row=state(user,aid,sid,repo,True)
        if old['revision']!=expected or expected>=100 or old.get('grant_state')!='GRANTED':raise BusinessRuleError('No current grant or revision changed. Reload.')
        if row['offering_status']!='OPEN' or local_timestamp(row['now_local'])>=local_timestamp(old['base_due_local']) or repo.has_submissions(aid,sid):raise BusinessRuleError('Revocation requires an open offering, a future class deadline and no submission records.')
        repo.insert_revocation(aid,sid,expected+1,old['base_due_local'],reason,ident(user.user_id))
        repo.audit(ident(user.user_id),'INDIVIDUAL_DEADLINE_REVOKED',f'assignment={aid}; student={sid}; revision={expected+1}')
        result=state(user,aid,sid,repo)[0]
        if result['grant_state']!='REVOKED' or result['revision']!=expected+1:raise BusinessRuleError('Revocation verification failed.')
        return result

# Fixed SQL fragments only; values remain bound by the caller.
def grant_aggregate(active,alias=''):
    if alias not in ('','x.'):raise ValueError('Invalid fixed alias')
    if not active:return f'MAX({alias}DUE_DATE)'
    return f"MAX(CASE WHEN {alias}GRANT_STATE='GRANTED' THEN {alias}DUE_DATE END) KEEP (DENSE_RANK LAST ORDER BY {alias}REVISION)"
