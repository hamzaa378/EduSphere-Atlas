"""Private bookmarks. Material access is rechecked on each list and mutation."""
from academics.registration_eligibility import ident
from core.exceptions import PermissionDeniedError, NotFoundError, ValidationError, BusinessRuleError

def actor(user):
    if not getattr(user,'is_authenticated',False) or getattr(user,'role',None) not in ('STUDENT','INSTRUCTOR','ADMIN'):
        raise PermissionDeniedError('Academic account required.')
    return ident(user.user_id)

def change(user,mid,payload,repo):
    uid=actor(user);mid=ident(mid)
    if not isinstance(payload,dict) or set(payload)!={'saved'} or type(payload['saved']) is not bool:raise ValidationError('Provide Boolean saved only.')
    with repo.transaction():
        repo.lock_user(uid)
        if payload['saved']:
            if not repo.allowed(user,mid):raise NotFoundError('Resource not found.')
            if not repo.exists(uid,mid):
                if repo.count(uid)>=500:raise BusinessRuleError('Bookmark limit reached (500). Remove an existing bookmark first.')
                repo.add(uid,mid)
        else:
            # Removing a private bookmark cannot disclose or change the resource.
            repo.remove(uid,mid)
    return {'material_id':mid,'saved':payload['saved']}
