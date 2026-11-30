"""Permission-checked, transactional bulk topic labeling for authorized questions."""
import re
from database.connection import oracle_transaction
from database.query import fetch_one
from database.schema import object_name
from core.constants import Roles
from core.exceptions import BusinessRuleError, PermissionDeniedError, ValidationError, NotFoundError
from .repository import get_question, question_has_attempts, question_access_for_instructor, set_question_topic


def bulk_topics(user, payload):
    if str(getattr(user, 'role', '')).upper() not in (Roles.INSTRUCTOR, Roles.ADMIN):
        raise PermissionDeniedError('Only an instructor or administrator may label questions.')
    if not isinstance(payload,dict) or type(payload.get('dry_run', False)) is not bool:
        raise ValidationError('Expected a valid bulk topic request.')
    raw_ids=payload.get('question_ids')
    if not isinstance(raw_ids,list) or not 1<=len(raw_ids)<=50:
        raise ValidationError('Choose between 1 and 50 questions.')
    ids=[]
    for raw in raw_ids:
        if isinstance(raw,bool) or not isinstance(raw,(str,int)):
            raise ValidationError('Question identifiers must be positive integers.')
        try: val=int(raw)
        except (TypeError, ValueError, OverflowError): raise ValidationError('Question identifiers must be positive integers.')
        if val<1 or str(raw).strip()!=str(val) or val>2_147_483_647:
            raise ValidationError('Question identifiers must be positive integers.')
        ids.append(val)
    if len(set(ids))!=len(ids): raise ValidationError('Duplicate question IDs are not allowed.')
    topic=payload.get('topic')
    if not isinstance(topic,str): raise ValidationError('Topic must be text.')
    topic=topic.strip()
    if len(topic)>80 or (topic and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _./-]{0,79}',topic)):
        raise ValidationError('Topic must be at most 80 safe characters.')
    dry=payload.get('dry_run',False)
    def validate_all():
        for qid in sorted(ids):
            # Lock target rows before checking attempts and writing; no partial commits.
            if not dry:
                locked=fetch_one(f'SELECT QUESTION_ID FROM {object_name("QUESTION")} WHERE QUESTION_ID=? FOR UPDATE',(qid,))
                if not locked: raise NotFoundError('Question not found.')
            if not get_question(qid): raise NotFoundError('Question not found.')
            if user.role==Roles.INSTRUCTOR and not question_access_for_instructor(
                    qid,user.instructor_id,user.user_id,edit=True):
                raise PermissionDeniedError('Cannot edit a question outside your bank.')
            if question_has_attempts(qid):
                raise BusinessRuleError('Question topic is locked after attempts begin.')
    if dry:
        validate_all()
        return {'dry_run':True,'validated_count':len(ids),'topic':topic or None,'question_ids':ids}
    with oracle_transaction():
        validate_all()
        for qid in ids:
            if set_question_topic(qid,topic or None)!=1:
                raise BusinessRuleError('Unable to save a question topic. No changes committed.')
    return {'dry_run':False,'updated_count':len(ids),'topic':topic or None}
