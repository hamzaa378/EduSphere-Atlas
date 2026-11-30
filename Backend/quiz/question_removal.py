"""Remove unused, author-owned bank questions only, in one transaction.

Attached questions, historical responses, draft references and version lineages
are preserved. The shared draft question lock prevents concurrent draft writes
from committing references to a question being deleted through this service.
"""
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError
from core.constants import Roles
from accounts.authorization import require_role
from database.connection import oracle_transaction
from database.query import fetch_one, execute
from database.schema import object_name as t
from core.audit import log_activity


def delete_unused_questions(user, payload):
    require_role(user.role, [Roles.INSTRUCTOR, Roles.ADMIN])
    if not isinstance(payload,dict) or set(payload) != {'question_ids','confirm'} or payload['confirm'] is not True:
        raise ValidationError('Confirm removal of the selected questions.')
    ids=payload['question_ids']
    if (not isinstance(ids,list) or not 1<=len(ids)<=50 or
            any(type(i) is not int or not 1<=i<=2147483647 for i in ids) or len(set(ids))!=len(ids)):
        raise ValidationError('Select 1–50 distinct question IDs.')
    with oracle_transaction():
        for qid in sorted(ids):
            row=fetch_one(f'SELECT QUESTION_ID, PROBLEM_ROOT_ID FROM {t("QUESTION")} WHERE QUESTION_ID=? FOR UPDATE',(qid,))
            if not row or not fetch_one(f'''SELECT 1 AS OK FROM {t('ACTIVITY_LOG')} WHERE USER_ID=?
                AND ACTIVITY_DESCRIPTION=? FETCH FIRST 1 ROW ONLY''',(int(user.user_id),f'QUESTION_ID={qid};CREATED')):
                raise PermissionDeniedError('Only your own existing questions can be removed.')
            if row.get('problem_root_id') is not None:
                raise BusinessRuleError(f'Question {qid} belongs to a problem version history.')
            for table,column in (('QUIZ_QUESTION','QUESTION_ID'),('QUIZ_RESPONSE','QUESTION_ID'),('QUIZ_QUESTION_GRADE','QUESTION_ID'),('QUESTION','PROBLEM_ROOT_ID')):
                if fetch_one(f'SELECT 1 AS OK FROM {t(table)} WHERE {column}=? FETCH FIRST 1 ROW ONLY',(qid,)):
                    raise BusinessRuleError(f'Question {qid} is attached, assessed or part of a version history. Remove only unused questions.')
            if fetch_one(f'''SELECT 1 AS OK FROM {t('EDU31_ASSESSMENT_DRAFT')} d,
                 JSON_TABLE(d.CONFIG_JSON, '$.sections[*].question_ids[*]' COLUMNS (QID NUMBER PATH '$' ERROR ON ERROR)) jt
                 WHERE jt.QID=? FETCH FIRST 1 ROW ONLY''',(qid,)):
                raise BusinessRuleError(f'Question {qid} is referenced by an assessment draft.')
        for qid in sorted(ids):
            for table in ('QUESTION_OPTION','QUESTION_NUMERIC_RULE','QUESTION_KEYWORD'):
                execute(f'DELETE FROM {t(table)} WHERE QUESTION_ID=?',(qid,))
            if execute(f'DELETE FROM {t("QUESTION")} WHERE QUESTION_ID=?',(qid,))!=1:
                raise BusinessRuleError('Question removal conflict; no questions removed.')
            log_activity(user.user_id,'QUESTION_REMOVED',f'QUESTION_ID={qid};REMOVED')
    return {'removed_ids':ids,'count':len(ids)}
