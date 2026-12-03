"""Safe instructor-only assignment reuse preview. Never creates live work."""
from core.exceptions import PermissionDeniedError,NotFoundError,ValidationError
from .repository import get_assignment,instructor_owns_offering
from learning.services import _offering_access,positive


def preview(user,assignment_id,target_offering_id):
    if user.role!='INSTRUCTOR':raise PermissionDeniedError('Only instructors may reuse assignments.')
    target=_offering_access(user,target_offering_id,edit=True)
    source=get_assignment(positive(assignment_id,'assignment_id'))
    if not source or not instructor_owns_offering(user.instructor_id,int(source['offering_id'])):
        raise NotFoundError('Assignment unavailable for reuse.')
    if source['submission_mode']=='CODE_ONLY':
        # Hidden test content must be copied through the existing authorized
        # coding configuration workflow, not a portable or local preset.
        raise ValidationError('Use coding configuration export and review separately; this preview supports written/file and web assignments.')
    return {'assignment_title':str(source['assignment_title'])[:175]+' copy',
            'assignment_description':str(source.get('assignment_description') or '')[:4000],
            'submission_mode':'WEB_PROJECT' if source.get('web_project_mode')=='Y' else 'ANY',
            'allow_resubmission':'Y' if source.get('allow_resubmission')=='Y' else 'N',
            'practice_max_marks':source.get('practice_max_marks') if source.get('is_practice')=='Y' and source.get('practice_max_marks') is not None else 10,
            'mode':'PRACTICE','component_id':None,'due_date':'','target_offering_id':target}


def rubric_preview(user,source_id,target_id):
    from .workflows import AssignmentWorkflow
    from .rubrics import normalize_rubric,points
    from .repository import assignment_has_submissions
    from decimal import Decimal,ROUND_FLOOR
    if user.role!='INSTRUCTOR':raise PermissionDeniedError('Only instructors may reuse rubrics.')
    source_id=positive(source_id,'source_id');target_id=positive(target_id,'target_id')
    if source_id==target_id:raise ValidationError('Choose a different source assignment.')
    target=get_assignment(target_id)
    if not target or not instructor_owns_offering(user.instructor_id,int(target['offering_id'])):raise NotFoundError('Target assignment unavailable.')
    _offering_access(user,target['offering_id'],edit=True)
    if assignment_has_submissions(target_id):raise ValidationError('Target assignment already has submissions.')
    source=AssignmentWorkflow.rubric(source_id,'INSTRUCTOR',instructor_id=user.instructor_id)['rubric']
    if not source:raise ValidationError('Source has no rubric.')
    normalized=normalize_rubric({'criteria':source['criteria']})
    maximum=points(target['practice_max_marks'] if target['component_id'] is None else target['official_max_marks'],'Target maximum',zero=False)
    # Allocate hundredths by largest remainder, preserving positive criteria.
    units=int(maximum*100);criteria=normalized['criteria'];total=sum(Decimal(str(c['max_points'])) for c in criteria)
    if maximum==total:return {'rubric':normalize_rubric({'criteria':criteria},required_total=maximum),'source_assignment_id':source_id,'target_assignment_id':target_id}
    if units<len(criteria):raise ValidationError('Target maximum cannot support all criteria.')
    exact=[Decimal(units-len(criteria))*Decimal(str(c['max_points']))/total for c in criteria]
    floors=[int(v.to_integral_value(rounding=ROUND_FLOOR)) for v in exact]
    for i in sorted(range(len(criteria)),key=lambda i:(-(exact[i]-floors[i]),i))[:units-len(criteria)-sum(floors)]:floors[i]+=1
    draft={'criteria':[{**c,'max_points':float(Decimal(f+1)/100)} for c,f in zip(criteria,floors)]}
    return {'rubric':normalize_rubric(draft,required_total=maximum),'source_assignment_id':source_id,'target_assignment_id':target_id}
