"""Append-only, formative contribution evidence for existing official text groups.
Candidate schema disabled by default. Self reports are not verified effort or marks.
"""
from django.conf import settings
from accounts.authorization import require_role
from academics.registration_eligibility import ident
from core.exceptions import ValidationError,BusinessRuleError,PermissionDeniedError
from database.query import fetch_all,fetch_one,execute
from database.schema import object_name as t
from .phase73_groups import team_context,group_detail
from .phase73_group_repository import OracleGroups
from .phase68_extensions import dbid
from .phase73_repository import require_enabled


def enabled():return bool(getattr(settings,'RC3B_GROUP_CONTRIBUTIONS_ENABLED',False))


def listing(user,team_id,repo=None):
    require_enabled();require_role(user.role,['STUDENT','INSTRUCTOR']);tid=ident(team_id);repo=repo or OracleGroups()
    team_context(user,tid,repo)
    if not enabled():return {'enabled':False,'items':[]}
    sql=f'SELECT STUDENT_ID,ENTRY_NO,CONTRIBUTION_TEXT,CREATED_AT FROM {t("RC3B_GROUP_CONTRIBUTION")} WHERE TEAM_ID=?';params=(tid,)
    if user.role=='STUDENT':sql+=' AND STUDENT_ID=?';params+=(ident(user.student_id),)
    rows=fetch_all(sql+' ORDER BY STUDENT_ID,ENTRY_NO FETCH FIRST 201 ROWS ONLY',params)
    if len(rows)>200:raise BusinessRuleError('Contribution inventory exceeds configured bound.')
    return {'enabled':True,'items':rows,'note':'Self-reported formative evidence; not official marks.'}


def append(user,team_id,payload,repo=None):
    require_enabled();require_role(user.role,['STUDENT']);tid=ident(team_id);repo=repo or OracleGroups()
    if not enabled():raise BusinessRuleError('Group contribution candidate is disabled.')
    if not isinstance(payload,dict) or set(payload)!={'text','expected_count','confirm'} or payload['confirm'] is not True:raise ValidationError('Explicitly confirm your contribution record.')
    body=payload['text'];expected=payload['expected_count']
    if not isinstance(body,str) or not body.strip() or '\x00' in body or len(body.strip().encode('utf8'))>1000 or type(expected) is not int or not 0<=expected<20:raise ValidationError('Use 1–1000 UTF-8 bytes and a current contribution count below 20.')
    sid=ident(user.student_id);team,_,_=team_context(user,tid,repo,True);aid=dbid(team['assignment_id'])
    with repo.transaction():
        repo.lock_assignment(aid);repo.serialize();repo.lock_team(tid)
        team_context(user,tid,repo,True)
        if group_detail(user,tid,repo)['finalized']:raise BusinessRuleError('Contribution history is frozen after group finalization.')
        row=fetch_one(f'SELECT COUNT(*) AS N,COALESCE(MAX(ENTRY_NO),0) AS LAST_NO FROM {t("RC3B_GROUP_CONTRIBUTION")} WHERE TEAM_ID=? AND STUDENT_ID=?',(tid,sid))
        if not row or int(row['n'])!=expected or int(row['last_no'])!=expected:raise BusinessRuleError('Contribution count changed. Reload.')
        if execute(f'INSERT INTO {t("RC3B_GROUP_CONTRIBUTION")} (TEAM_ID,STUDENT_ID,ENTRY_NO,CONTRIBUTION_TEXT,ACTOR_USER_ID) VALUES (?,?,?,?,?)',(tid,sid,expected+1,body.strip(),ident(user.user_id)))!=1:raise BusinessRuleError('Contribution write not confirmed.')
        repo.audit(ident(user.user_id),'GROUP_CONTRIBUTION_ADDED',f'team={tid}; entry={expected+1}')
        return listing(user,tid,repo)
