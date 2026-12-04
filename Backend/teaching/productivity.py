"""RC3-F unified teaching inventory, private read-only integration and bulk draft scheduling."""
from core.exceptions import PermissionDeniedError, ValidationError, BusinessRuleError
from database.query import fetch_one,fetch_all,execute
from database.schema import object_name as t
from database.connection import oracle_transaction
from academics.repository import instructor_offerings
from academic_suite.grading_workload import grading_workload,safe_identifier
from insights.services import schedule
from learning import services as learning
from academic_suite.teaching_blueprint import teaching_blueprint
from learning.rc3a_delivery import export_template
from django.conf import settings
from urllib.parse import urlsplit
import hashlib,hmac,json,re
from core.audit import log_activity
from decimal import Decimal,InvalidOperation

def teacher(user):
    if getattr(user,'role',None)!='INSTRUCTOR' or not getattr(user,'instructor_id',None) or user.account_status!='ACTIVE':raise PermissionDeniedError('Assigned active instructor required.')

def overview(user,offering_id=None):
    teacher(user)
    rows=instructor_offerings(int(user.user_id));rows=[{'offering_id':safe_identifier(r['offering_id'],'offering_id'),'course_code':str(r['course_code'])[:32],'course_name':str(r['course_name'])[:160],'section_code':str(r['section_code'])[:32],'status':str(r['offering_status'])} for r in rows]
    if len(rows)>100:raise BusinessRuleError('Teaching inventory exceeds 100 classes.')
    allowed={r['offering_id'] for r in rows}
    if len(allowed)!=len(rows):raise BusinessRuleError('Duplicate teaching inventory.')
    oid=safe_identifier(offering_id,'offering_id') if offering_id not in (None,'') else None
    if oid is not None and oid not in allowed:raise PermissionDeniedError('Not assigned to this class.')
    # Large class sets require explicit course selection instead of fan-out.
    workload=grading_workload(user,oid) if oid is not None or len(rows)<=40 else None
    deadlines=schedule(user,oid) if oid is not None or len(rows)<=40 else None
    if workload and len(workload['activities'])>500:
        if oid is not None:raise BusinessRuleError('Course workload exceeds the report limit.')
        workload=None
    current={int(r['offering_id']) for r in instructor_offerings(int(user.user_id))}
    if current!=allowed:raise BusinessRuleError('Teaching assignments changed; reload.')
    return {'courses':rows,'workload':workload,'calendar':deadlines,'selected_offering_id':oid,'requires_selection':workload is None,'read_only':True}

def fingerprint(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),default=str).encode('utf8')).hexdigest()

def archive_preview(user,oid):
    teacher(user);oid=learning._offering_access(user,oid)
    row=fetch_one(f'SELECT OFFERING_STATUS,SEMESTER_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=?',(oid,))
    if not row:raise BusinessRuleError('Course unavailable.')
    path=learning.path(user,oid)
    if path.get('modules_truncated') or path.get('lessons_truncated'):raise BusinessRuleError('Incomplete course teaching content.')
    content=export_template(user,oid) if path['modules'] else {'format':'edusphere-learning-blueprint-v1','modules':[]}
    activities=teaching_blueprint(user,oid)
    learning._offering_access(user,oid)
    return {'schema':'atlas-teaching-retention-preview-v1','offering_id':oid,'semester_id':int(row['semester_id']),'status':row['offering_status'],'learning':content,'activity_outline':activities,'sha256':fingerprint([content,activities]),'read_only':True,'note':'Teaching-content snapshot only; no archival, deletion, grades, submissions, files or retention changes performed.'}

def bulk_schedule(user,oid,payload):
    teacher(user);oid=learning._offering_access(user,oid,edit=True)
    if not isinstance(payload,dict) or set(payload)!={'module_ids','publish_at','dry_run','preview_sha256'} or type(payload['dry_run']) is not bool:raise ValidationError('Exact bulk scheduling fields required.')
    ids=payload['module_ids']
    if not isinstance(ids,list) or not 1<=len(ids)<=20 or any(type(x) is not int or not 1<=x<=2147483647 for x in ids) or len(ids)!=len(set(ids)):raise ValidationError('Select 1–20 distinct module IDs.')
    when=learning._publish_time(payload['publish_at'])
    if when is None:raise ValidationError('Scheduled release time required.')
    with oracle_transaction():
        # Serialize against other module edits and recheck all selected objects.
        rows=[]
        for mid in sorted(ids):
            r=learning._module(mid,lock=True)
            if int(r['offering_id'])!=oid:raise PermissionDeniedError('Module outside selected class.')
            if r['status']!='DRAFT':raise BusinessRuleError('Only draft modules can be rescheduled.')
            snapshot=fetch_one(f'SELECT PUBLISH_AT,UPDATED_AT FROM {t("EDU18_MODULE")} WHERE MODULE_ID=?',(mid,))
            rows.append({'module_id':mid,'publish_at':str(snapshot['publish_at']),'updated_at':str(snapshot['updated_at'])})
        learning._offering_access(user,oid,edit=True)
        token=hmac.new(settings.SECRET_KEY.encode('utf8'),fingerprint([int(user.user_id),oid,str(when),rows]).encode('ascii'),hashlib.sha256).hexdigest()
        if not payload['dry_run']:
            if not isinstance(payload['preview_sha256'],str) or not hmac.compare_digest(payload['preview_sha256'],token):raise BusinessRuleError('Bulk preview changed; preview again.')
            for mid in sorted(ids):
                changed=execute(f"UPDATE {t('EDU18_MODULE')} SET PUBLISH_AT=?,UPDATED_AT=SYSTIMESTAMP WHERE MODULE_ID=? AND OFFERING_ID=? AND STATUS='DRAFT'",(when,mid,oid))
                if changed!=1:raise BusinessRuleError('Module changed; no batch committed.')
            log_activity(user.user_id,'BULK_MODULE_SCHEDULED',f'Offering {oid}; count {len(ids)}')
        return {'modules':rows,'publish_at':str(when),'preview_sha256':token,'applied':not payload['dry_run'],'note':'Draft scheduling only; modules remain unpublished.'}

def branding():
    name=str(getattr(settings,'RC3F_INSTITUTION_NAME','')).strip()
    if len(name)>80 or any(ord(c)<32 for c in name):return {'institution_name':''}
    return {'institution_name':name}

def sso_readiness(user):
    if user.role!='ADMIN':raise PermissionDeniedError('Administrator required.')
    issuer=getattr(settings,'RC3F_OIDC_ISSUER','');client=getattr(settings,'RC3F_OIDC_CLIENT_ID','');valid=False
    try:
        p=urlsplit(issuer);valid=p.scheme=='https' and bool(p.hostname) and not p.username and not p.password and not p.query and not p.fragment and not any(c.isspace() for c in issuer)
    except ValueError:pass
    return {'issuer_format_valid':valid,'client_identifier_configured':bool(client and len(client)<=256),'login_enabled':False,'provider_verified':False,'note':'Planning only. No identity-provider traffic, callbacks, account linking or token acceptance enabled.'}


def config_template(user,oid):
    teacher(user);oid=learning._offering_access(user,oid)
    row=fetch_one(f'SELECT SCHEME_ID,SCHEME_NAME FROM {t("GRADING_SCHEME")} WHERE OFFERING_ID=?',(oid,))
    components=[]
    if row:
        data=fetch_all(f'SELECT COMPONENT_NAME,COMPONENT_TYPE,WEIGHT_PERCENTAGE,MAX_MARKS FROM {t("ASSESSMENT_COMPONENT")} WHERE SCHEME_ID=? ORDER BY COMPONENT_ID FETCH FIRST 201 ROWS ONLY',(int(row['scheme_id']),))
        if len(data)>200:raise BusinessRuleError('Course configuration exceeds 200 components.')
        for c in data:
            try:
                weight,maximum=Decimal(str(c['weight_percentage'])),Decimal(str(c['max_marks']))
                if not weight.is_finite() or not maximum.is_finite() or not 0<=weight<=100 or maximum<=0:raise ValueError()
            except (InvalidOperation,ValueError,TypeError):raise BusinessRuleError('Invalid source grading configuration.') from None
            components.append({'component_name':str(c['component_name'])[:160],'component_type':str(c['component_type']),'weight_percentage':str(weight),'max_marks':str(maximum)})
    outline=teaching_blueprint(user,oid);learning._offering_access(user,oid)
    return {'schema':'atlas-course-config-template-v1','scheme_name':str(row['scheme_name']) if row else None,'components':components,'activity_outline':outline,'draft_only':True,'note':'Configuration snapshot. Apply only through authorized course reuse or grading setup; no automatic grading scheme changes.'}
