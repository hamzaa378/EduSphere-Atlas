"""Staff-only bounded exchange and released-result analysis."""
import json
from decimal import Decimal
from rest_framework.response import Response
from accounts.permissions import IsInstructorOrAdmin
from accounts.authorization import require_role
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from database.query import fetch_all
from database.schema import object_name as t
from .views import NoStoreQuizAPIView
from .services import QuizService
from .repository import get_quiz_context
from assignments.repository import instructor_owns_offering
from .rc3b_exchange import export_row
from .bulk_import import normalize_import


def export_questions(user,payload):
    require_role(user.role,['INSTRUCTOR','ADMIN'])
    if not isinstance(payload,dict) or set(payload)!={'question_ids','confirm'} or payload['confirm'] is not True:
        raise ValidationError('Explicitly confirm private answer-key export.')
    ids=payload['question_ids']
    if not isinstance(ids,list) or not 1<=len(ids)<=50 or any(type(i) is not int or not 1<=i<=10**15 for i in ids) or len(set(ids))!=len(ids):
        raise ValidationError('Select 1–50 distinct positive question identifiers.')
    questions=[]
    for qid in ids:
        # Existing detail service rechecks bank authorization for every question.
        detail=QuizService.question_detail(user.role,qid,user.instructor_id,user.user_id)
        questions.append(export_row(detail))
    result={'questions':normalize_import({'questions':questions})}
    if len(json.dumps(result,ensure_ascii=False,allow_nan=False).encode('utf8'))>250000:
        raise BusinessRuleError('Export exceeds 250 KB; select a smaller batch.')
    return result


def question_statistics(user,quiz_id):
    require_role(user.role,['INSTRUCTOR','ADMIN'])
    q=get_quiz_context(quiz_id)
    if not q:raise NotFoundError('Quiz not found.')
    if user.role=='INSTRUCTOR' and not instructor_owns_offering(user.instructor_id,q['offering_id']):raise PermissionDeniedError('Assigned instructor required.')
    # All released attempt-question scores, not unique student grades. No keys,
    # text, responses, or identities. Suppress low-distinct-learner groups.
    rows=fetch_all(f'''SELECT qq.QUESTION_ID,qq.QUESTION_ORDER,qq.QUESTION_MARKS,
        COUNT(qqg.QUESTION_ID) AS SAMPLE_COUNT,
        COUNT(DISTINCT CASE WHEN qqg.QUESTION_ID IS NOT NULL THEN qa.STUDENT_ID END) AS LEARNERS,
        SUM(CASE WHEN qqg.QUESTION_ID IS NOT NULL AND (qqg.MARKS_AWARDED IS NULL OR qqg.MARKS_AWARDED<0 OR qqg.MARKS_AWARDED>qq.QUESTION_MARKS OR qqg.MAX_MARKS<>qq.QUESTION_MARKS OR qqg.MAX_MARKS IS NULL OR qg.RELEASED_AT IS NULL) THEN 1 ELSE 0 END) AS INVALID_COUNT,
        AVG(qqg.MARKS_AWARDED) AS MEAN_MARKS
      FROM {t('QUIZ_QUESTION')} qq
      LEFT JOIN {t('QUIZ_ATTEMPT')} qa ON qa.QUIZ_ID=qq.QUIZ_ID AND qa.SUBMITTED_AT IS NOT NULL
      LEFT JOIN {t('QUIZ_GRADING')} qg ON qg.ATTEMPT_ID=qa.ATTEMPT_ID AND qg.GRADING_STATUS='RELEASED'
      LEFT JOIN {t('QUIZ_QUESTION_GRADE')} qqg ON qqg.GRADING_ID=qg.GRADING_ID AND qqg.QUESTION_ID=qq.QUESTION_ID
      WHERE qq.QUIZ_ID=? GROUP BY qq.QUESTION_ID,qq.QUESTION_ORDER,qq.QUESTION_MARKS
      ORDER BY qq.QUESTION_ORDER,qq.QUESTION_ID FETCH FIRST 501 ROWS ONLY''',(quiz_id,))
    if len(rows)>500:raise BusinessRuleError('Question statistics limit exceeded.')
    items=[]
    for r in rows:
        count=int(r['sample_count']);learners=int(r['learners']);invalid=int(r['invalid_count'] or 0);maximum=Decimal(str(r['question_marks']))
        mean=r['mean_marks'];available=learners>=3 and invalid==0 and maximum.is_finite() and maximum>0 and mean is not None
        items.append({'question_id':int(r['question_id']),'question_order':int(r['question_order']), 'sample_count':count,'distinct_learners':learners,'invalid_count':invalid,'mean_percent':str((Decimal(str(mean))*100/maximum).quantize(Decimal('.01'))) if available else None})
    return {'quiz_id':quiz_id,'items':items,'basis':'Released attempt-question grades; repeated attempts count independently; percentages suppressed below three distinct learners or invalid marks.'}


class QuestionExchangeView(NoStoreQuizAPIView):
    permission_classes=[IsInstructorOrAdmin]
    def post(self,request):return Response({'success':True,'data':export_questions(request.user,request.data)})


class QuizQuestionStatisticsView(NoStoreQuizAPIView):
    permission_classes=[IsInstructorOrAdmin]
    def get(self,request,quiz_id):return Response({'success':True,'data':question_statistics(request.user,quiz_id)})

class QuizItemQualityView(NoStoreQuizAPIView):
    permission_classes=[IsInstructorOrAdmin]
    def get(self,request,quiz_id):
        from .rc3d_item_quality import report
        return Response({'success':True,'data':report(request.user,quiz_id)})
