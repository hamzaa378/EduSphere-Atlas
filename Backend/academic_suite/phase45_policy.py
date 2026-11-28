"""Revision-controlled academic plans and research milestones. No grade writes."""
import json,re
from datetime import date
from academics.registration_eligibility import ident,decimal_value,require_role
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError,PermissionDeniedError
from .phase43_policy import staff
from .attainment import attainment


def exact(p,keys):
    if not isinstance(p,dict) or set(p)!=set(keys.split()):raise ValidationError('Invalid request fields.')

def text(v,limit):
    if not isinstance(v,str) or not 1<=len(v.strip())<=limit or any(ord(c)<32 for c in v):raise ValidationError('Invalid text.')
    return v.strip()

def code(v):
    v=text(v,24).upper()
    if not re.fullmatch(r'[A-Z][A-Z0-9_-]{0,23}',v):raise ValidationError('Invalid outcome code.')
    return v

def rev(v):
    if type(v) is not int or not 0<=v<2147483647:raise ValidationError('Invalid revision.')
    return v

def confirm(p):
    if p['confirm'] is not True:raise ValidationError('Explicit confirmation required.')
    return rev(p['expected_revision'])

def encode(p):
    s=json.dumps(p,ensure_ascii=True,separators=(',',':'),sort_keys=True)
    if len(s.encode('utf8'))>4000:raise ValidationError('Plan exceeds 4000-byte storage limit.')
    return s

def program_plan(p):
    exact(p,'outcomes');out=[];seen=set()
    if not isinstance(p['outcomes'],list) or not 1<=len(p['outcomes'])<=30:raise ValidationError('Provide 1–30 program outcomes.')
    for item in p['outcomes']:
        exact(item,'code description');c=code(item['code'])
        if c in seen:raise ValidationError('Duplicate outcome code.')
        seen.add(c);out.append({'code':c,'description':text(item['description'],240)})
    result={'outcomes':out};encode(result);return result

def offering_plan(p,program,components):
    exact(p,'threshold_percent outcomes');threshold=decimal_value(p['threshold_percent'],100)
    if not threshold:raise ValidationError('Threshold must be positive.')
    allowed={i['code'] for i in program['outcomes']};out=[];seen=set()
    if not isinstance(p['outcomes'],list) or not 1<=len(p['outcomes'])<=30:raise ValidationError('Provide 1–30 course outcomes.')
    for item in p['outcomes']:
        exact(item,'code description component_ids plo_codes');c=code(item['code'])
        if c in seen:raise ValidationError('Duplicate course outcome.')
        seen.add(c);ids=item['component_ids'];links=item['plo_codes']
        if not isinstance(ids,list) or not 1<=len(ids)<=30 or not isinstance(links,list) or not 1<=len(links)<=30:raise ValidationError('Map components and program outcomes.')
        ids=[ident(i) for i in ids];links=[code(i) for i in links]
        if len(set(ids))!=len(ids) or len(set(links))!=len(links) or not set(ids)<=set(components) or not set(links)<=allowed:raise ValidationError('Duplicate or out-of-scope mapping.')
        out.append({'code':c,'description':text(item['description'],240),'component_ids':ids,'plo_codes':links})
    result={'threshold_percent':str(threshold),'outcomes':out};encode(result);return result

def plan(user,kind,key,repo,owns,payload=None):
    key=ident(key)
    if kind=='program':require_role(user,'ADMIN')
    elif kind=='offering':staff(user,key,owns)
    else:raise ValidationError('Unknown plan kind.')
    with repo.transaction():
        context=repo.context(kind,key,lock=payload is not None)
        if not context:raise NotFoundError('Academic record not found.')
        if kind=='offering':staff(user,key,owns)
        row=repo.plan(kind,key);current=int(row['revision']) if row else 0
        saved=json.loads(row['plan_json']) if row else None
        program=repo.plan('program',int(context['program_id'])) if kind=='offering' else None
        program_revision=int(program['revision']) if program else 0
        if payload is not None:
            exact(payload,'expected_revision confirm plan' if kind=='program' else 'expected_revision confirm plan program_revision')
            if confirm(payload)!=current:raise BusinessRuleError('Plan changed. Reload.')
            if kind=='program':saved=program_plan(payload['plan'])
            else:
                if rev(payload['program_revision'])!=program_revision or not program:raise BusinessRuleError('Program outcomes changed or not configured. Reload.')
                saved=offering_plan(payload['plan'],program_plan(json.loads(program['plan_json'])),repo.components(key))
            repo.save_plan(kind,key,encode(saved),current,program_revision,int(context['program_id']))
            repo.audit(ident(user.user_id),'OUTCOME_PLAN_SAVED',f'{kind}={key}; revision={current+1}')
            current+=1;row={'program_revision':program_revision,'program_id':int(context['program_id'])}
        result={'id':key,'revision':current,'plan':saved}
        if kind=='offering':
            linked=int(row['program_revision']) if row else 0
            result.update(program_id=int(context['program_id']),program_revision=program_revision,linked_program_revision=linked,stale=bool(row and (linked!=program_revision or int(row['program_id'])!=int(context['program_id']))),program_outcomes=json.loads(program['plan_json'])['outcomes'] if program else [],component_ids=repo.components(key))
        return result

def saved_attainment(user,oid,repo,owns,inventory):
    # Read plan + mappings from the same operation; results are advisory and not historical snapshots.
    d=plan(user,'offering',oid,repo,owns)
    if not d['plan'] or d['stale']:raise BusinessRuleError('Save or refresh the course outcome plan first.')
    p=d['plan'];result=attainment(user,oid,{'threshold_percent':p['threshold_percent'],'outcomes':[{'code':x['code'],'component_ids':x['component_ids']} for x in p['outcomes']]},owns,inventory)
    result['plan_revision']=d['revision'];result['program_revision']=d['program_revision'];result['mapping_saved']=True
    result['plo_links']={x['code']:x['plo_codes'] for x in p['outcomes']}
    return result

def date_value(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValidationError('Use YYYY-MM-DD.')
    try:return date.fromisoformat(v)
    except ValueError:raise ValidationError('Invalid date.') from None

def create_project(user,p,repo):
    require_role(user,'ADMIN');exact(p,'student_id semester_id supervisor_id kind title milestones confirm')
    if p['confirm'] is not True or p['kind'] not in ('THESIS','CAPSTONE'):raise ValidationError('Confirm and select project type.')
    sid,term,sup=(ident(p[k]) for k in ('student_id','semester_id','supervisor_id'))
    title=text(p['title'],200);items=p['milestones']
    if not isinstance(items,list) or not 1<=len(items)<=20:raise ValidationError('Provide 1–20 milestones.')
    milestones=[]
    for m in items:
        exact(m,'title due_date');milestones.append((text(m['title'],160),date_value(m['due_date'])))
    if len({m[0].casefold() for m in milestones})!=len(milestones):raise ValidationError('Duplicate milestone title.')
    if milestones!=sorted(milestones,key=lambda m:m[1]):raise ValidationError('Milestones must be ordered by due date.')
    with repo.transaction():
        bounds=repo.project_context(sid,term,sup)
        if not bounds:raise BusinessRuleError('Active student, supervisor and semester required.')
        if any(not bounds[0]<=m[1]<=bounds[1] for m in milestones):raise ValidationError('Milestone outside semester.')
        if repo.project(sid,term):raise BusinessRuleError('Student already has a project in this semester.')
        repo.insert_project(sid,term,sup,p['kind'],title,milestones)
        repo.audit(ident(user.user_id),'RESEARCH_PROJECT_CREATED',f'student={sid}; semester={term}')
    return {'student_id':sid,'semester_id':term,'revision':1,'status':'ACTIVE'}

def project_access(user,row):
    if not getattr(user,'is_authenticated',False) or not row:raise NotFoundError('Project not found.')
    if user.role=='ADMIN':return
    if user.role=='INSTRUCTOR' and ident(user.instructor_id)==int(row['supervisor_id']):return
    if user.role=='STUDENT' and ident(user.student_id)==int(row['student_id']):return
    raise NotFoundError('Project not found.')

def project_detail(user,sid,term,repo):
    sid,term=ident(sid),ident(term);row=repo.project(sid,term);project_access(user,row)
    return {'project':row,'milestones':repo.milestones(sid,term)}

def milestone_change(user,sid,term,number,p,repo):
    if not getattr(user,'is_authenticated',False) or user.role not in ('ADMIN','INSTRUCTOR'):raise PermissionDeniedError('Staff only.')
    sid,term,number=ident(sid),ident(term),ident(number);exact(p,'expected_revision confirm status feedback');expected=confirm(p)
    if p['status'] not in ('ACCEPTED','REVISION_REQUIRED'):raise ValidationError('Invalid milestone review.')
    feedback=text(p['feedback'],500)
    with repo.transaction():
        row=repo.project(sid,term,lock=True);project_access(user,row)
        if row['status']!='ACTIVE' or int(row['revision'])!=expected:raise BusinessRuleError('Project closed or changed. Reload.')
        if not any(int(m['milestone_no'])==number for m in repo.milestones(sid,term)):raise NotFoundError('Milestone not found.')
        repo.review(sid,term,number,p['status'],feedback,expected)
        repo.audit(ident(user.user_id),'RESEARCH_MILESTONE_REVIEWED',f'student={sid}; semester={term}; milestone={number}')
        return {'revision':expected+1,'status':p['status']}

def close_project(user,sid,term,p,repo):
    require_role(user,'ADMIN');sid,term=ident(sid),ident(term);exact(p,'expected_revision confirm');expected=confirm(p)
    with repo.transaction():
        row=repo.project(sid,term,lock=True);project_access(user,row)
        ms=repo.milestones(sid,term)
        if row['status']!='ACTIVE' or int(row['revision'])!=expected or not ms or any(m['status']!='ACCEPTED' for m in ms):raise BusinessRuleError('Project changed or milestones not accepted.')
        repo.close(sid,term,expected);repo.audit(ident(user.user_id),'RESEARCH_PROJECT_COMPLETED',f'student={sid}; semester={term}')
        return {'revision':expected+1,'status':'COMPLETED'}
