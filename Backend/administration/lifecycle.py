"""Signed, selective, atomic semester rollover of offering shells only."""
import time,hmac,hashlib,json,re
from academics.registration_eligibility import ident,require_role,interval
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError

MAX_COPY=50

def fields(data,commit):
    keys={'source_semester_id','target_semester_id','offering_ids','copy_instructors'}
    if commit:keys|={'preview_token','confirm'}
    if not isinstance(data,dict) or set(data)!=keys:raise ValidationError('Exact rollover fields required.')
    source,target=ident(data['source_semester_id']),ident(data['target_semester_id'])
    ids=data['offering_ids']
    if source==target or not isinstance(ids,list) or not 1<=len(ids)<=MAX_COPY or type(data['copy_instructors']) is not bool:raise ValidationError('Select 1–50 offerings and different semesters.')
    ids=sorted(ident(x) for x in ids)
    if len(set(ids))!=len(ids):raise ValidationError('Duplicate offering selections.')
    if commit and (data['confirm'] is not True or not isinstance(data['preview_token'],str) or len(data['preview_token'])>100):raise ValidationError('Explicit confirmation and preview required.')
    return source,target,ids,data['copy_instructors']

def plan(source,target,ids,copy,terms,rows,active):
    terms={int(t['semester_id']):t for t in terms}
    if source not in terms or target not in terms:raise NotFoundError('Semester not found.')
    if terms[source]['end_date']>=terms[target]['start_date']:raise BusinessRuleError('Target semester must start after source ends.')
    if terms[target]['end_date']<terms[target]['today']:raise BusinessRuleError('Target semester has ended.')
    if len(rows)>1500:raise BusinessRuleError('Rollover inventory too large.')
    byid={int(r['offering_id']):r for r in rows}
    if len(byid)!=len(rows):raise BusinessRuleError('Inconsistent offering inventory.')
    existing=[r for r in rows if int(r['semester_id'])==target]
    occupied={(int(r['course_id']),str(r['section_code']).upper()) for r in existing}
    proposed=[]; blockers=[]
    for oid in ids:
        r=byid.get(oid)
        if r is None or int(r['semester_id'])!=source or r['offering_status']=='CANCELLED':raise ValidationError('Source offering not available for rollover.')
        key=(int(r['course_id']),str(r['section_code']).upper())
        item={'source_offering_id':oid,'course_id':key[0],'section_code':str(r['section_code']), 'slot_day':r['slot_day'],'start_time':r['start_time'],'end_time':r['end_time'],'capacity':int(r['capacity']),'semester_id':target,'offering_status':'PLANNED','instructor_ids':sorted(int(i) for i in r['instructor_ids']) if copy else []}
        if key in occupied:blockers.append({'offering_id':oid,'reason':'DUPLICATE_SECTION'})
        occupied.add(key)
        if item['capacity']<=0 or not item['section_code'].strip():raise BusinessRuleError('Invalid source offering.')
        if not interval(item):blockers.append({'offering_id':oid,'reason':'INCOMPLETE_SLOT'})
        if set(item['instructor_ids'])-set(active):blockers.append({'offering_id':oid,'reason':'INACTIVE_INSTRUCTOR'})
        for other in existing+proposed:
            if other['offering_status'] not in ('PLANNED','OPEN'):continue
            if not set(other['instructor_ids'])&set(item['instructor_ids']):continue
            a,b=interval(item),interval(other)
            if not a or not b or (a[0]==b[0] and a[1]<b[2] and b[1]<a[2]):blockers.append({'offering_id':oid,'reason':'INSTRUCTOR_CONFLICT_OR_UNKNOWN_SLOT'})
        proposed.append(item)
    return {'source_semester_id':source,'target_semester_id':target,'copy_instructors':copy,'terms': [terms[source],terms[target]],'offerings':proposed,'blockers':blockers,'can_commit':not blockers}

def sign(secret,actor,stamp,p):
    return hmac.new(secret.encode(),json.dumps(['edu41-rollover',actor,stamp,p],sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()

def rollover(user,data,repo,secret,*,commit=False,now=None):
    require_role(user,'ADMIN'); actor=ident(user.user_id);source,target,ids,copy=fields(data,commit)
    now=int(time.time() if now is None else now)
    def snapshot(lock):return plan(source,target,ids,copy,*repo.snapshot(source,target,lock=lock))
    if not commit:
        p=snapshot(False);return {**p,'read_only':True,'preview_token':str(now)+'.'+sign(secret,actor,now,p) if p['can_commit'] else None}
    try:
        stamp,digest=data['preview_token'].split('.');stamp=int(stamp)
        if not 0<=now-stamp<=600 or not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError()
    except (ValueError,TypeError):raise ValidationError('Invalid or expired rollover preview.') from None
    with repo.transaction():
        p=snapshot(True)
        if not p['can_commit'] or not hmac.compare_digest(digest,sign(secret,actor,stamp,p)):raise BusinessRuleError('Rollover conditions changed. Preview again.')
        created=[repo.create(actor,row) for row in p['offerings']]
    return {'read_only':False,'target_semester_id':target,'created':created,'created_count':len(created)}
