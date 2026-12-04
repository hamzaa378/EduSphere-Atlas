"""Opt-in versioned teaching file repository; no official marks or student files.
Candidate Oracle schema must be independently verified before enabling.
"""
import hashlib
from collections.abc import Mapping
from django.conf import settings
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from database.query import fetch_all, fetch_one, execute
from core.audit import log_activity
from database.connection import oracle_transaction
from database.schema import object_name as table
from assignments.submission_content import prepare_submission, MAX_FILE_BYTES
from . import services as svc

MAX_RESOURCES=500
MAX_VERSIONS=10
MAX_COURSE_BYTES=128*1024*1024
PAGE=25


def enabled():
    return bool(getattr(settings,'RC3A_RESOURCE_LIBRARY_ENABLED',False))


def require_enabled():
    if not enabled():
        raise BusinessRuleError('Versioned resource library is not enabled.')


def scope(user, offering_id, edit=False):
    return svc._offering_access(user,offering_id,edit=edit)


def student_modules(user, oid):
    p=svc.path(user,oid)
    if p.get('modules_truncated') or p.get('lessons_truncated'):
        return []
    return [int(m['module_id']) for m in p['modules'] if not m.get('locked') and not m.get('lessons_truncated')]


def visible_filter(user,oid):
    if svc._role(user)!='STUDENT':
        return '',()
    ids=student_modules(user,oid)
    module_clause='r.MODULE_ID IS NULL'
    if ids:
        module_clause+=' OR r.MODULE_ID IN ('+','.join('?' for _ in ids)+')'
    return " AND r.STATUS='PUBLISHED' AND (r.PUBLISH_AT IS NULL OR r.PUBLISH_AT<=LOCALTIMESTAMP) AND ("+module_clause+")",tuple(ids)


def listing(user,offering_id,after=None,search=''):
    oid=scope(user,offering_id)
    if not enabled():return {'enabled':False,'items':[],'next_cursor':None}
    cursor=0 if after in (None,'') else svc.positive(after,'after')
    q=svc.limited_text(search,'search',80,optional=True)
    filt,params=visible_filter(user,oid)
    rows=fetch_all(f'''SELECT r.RESOURCE_ID,r.MODULE_ID,r.TITLE,r.FOLDER_LABEL,r.TAG_LABEL,r.STATUS,r.PUBLISH_AT,
        r.CURRENT_VERSION,v.FILE_NAME,v.BYTE_COUNT,v.CREATED_AT
        FROM {table('RC3A_RESOURCE')} r JOIN {table('RC3A_RESOURCE_VERSION')} v
        ON v.RESOURCE_ID=r.RESOURCE_ID AND v.VERSION_NO=r.CURRENT_VERSION
        WHERE r.OFFERING_ID=? AND r.RESOURCE_ID>? {filt}
        AND (? IS NULL OR INSTR(LOWER(r.TITLE||' '||r.FOLDER_LABEL||' '||r.TAG_LABEL),LOWER(?))>0)
        ORDER BY r.RESOURCE_ID FETCH FIRST {PAGE+1} ROWS ONLY''',(oid,cursor,*params,q or None,q or None))
    more=len(rows)>PAGE; rows=rows[:PAGE]
    return {'enabled':True,'items':rows,'next_cursor':int(rows[-1]['resource_id']) if more else None}


def _lock_course(user,oid):
    row=fetch_one(f'SELECT OFFERING_ID FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,))
    if not row:raise NotFoundError('Class not found.')
    scope(user,oid,edit=True)


def _file(upload):
    data=prepare_submission('FILE',uploaded_file=upload)
    body=data['file_bytes']
    return data['file_name'],body,hashlib.sha256(body).hexdigest()


def _quota(oid,extra):
    row=fetch_one(f'''SELECT COALESCE(SUM(v.BYTE_COUNT),0) AS N FROM {table('RC3A_RESOURCE_VERSION')} v
       JOIN {table('RC3A_RESOURCE')} r ON r.RESOURCE_ID=v.RESOURCE_ID WHERE r.OFFERING_ID=?''',(oid,))
    if int(row['n'])+extra>MAX_COURSE_BYTES:raise BusinessRuleError('Course resource storage quota reached.')


def _insert_version(rid,version,user,name,body,digest):
    execute(f'''INSERT INTO {table('RC3A_RESOURCE_VERSION')}
       (RESOURCE_ID,VERSION_NO,FILE_NAME,BYTE_COUNT,SHA256_HEX,FILE_BYTES,CREATED_BY_USER_ID)
       VALUES (?,?,?,?,?,?,?)''',(rid,version,name,len(body),digest,body,int(user.user_id)))


def create(user,offering_id,payload,upload):
    require_enabled();oid=scope(user,offering_id,edit=True)
    if not isinstance(payload,Mapping) or set(payload)-{'title','folder_label','tag_label','module_id','publish_at','file'}:raise ValidationError('Unsupported resource fields.')
    title=svc.limited_text(payload.get('title'),'title',160)
    folder=svc.limited_text(payload.get('folder_label'),'folder',80,optional=True)
    tag=svc.limited_text(payload.get('tag_label'),'tag',80,optional=True)
    mid=None if payload.get('module_id') in (None,'') else svc.positive(payload['module_id'],'module_id')
    when=svc._publish_time(payload.get('publish_at'))
    name,body,digest=_file(upload)
    with oracle_transaction():
        _lock_course(user,oid)
        if mid is not None and int(svc._module(mid)['offering_id'])!=oid:
            raise PermissionDeniedError('Module belongs to another class.')
        row=fetch_one(f'SELECT COUNT(*) AS N FROM {table("RC3A_RESOURCE")} WHERE OFFERING_ID=?',(oid,))
        if int(row['n'])>=MAX_RESOURCES:raise BusinessRuleError('Course resource count limit reached.')
        _quota(oid,len(body))
        rid=int(fetch_one(f'SELECT {table("RC3A_RESOURCE_SEQ")}.NEXTVAL AS N FROM DUAL')['n'])
        execute(f'''INSERT INTO {table('RC3A_RESOURCE')}
          (RESOURCE_ID,OFFERING_ID,MODULE_ID,TITLE,FOLDER_LABEL,TAG_LABEL,PUBLISH_AT,CREATED_BY_USER_ID)
          VALUES (?,?,?,?,?,?,?,?)''',(rid,oid,mid,title,folder or None,tag or None,when,int(user.user_id)))
        _insert_version(rid,1,user,name,body,digest)
        log_activity(int(user.user_id),'RESOURCE_CREATED',f'course={oid};resource={rid};version=1')
    return {'resource_id':rid,'current_version':1,'status':'DRAFT'}


def _record(oid,rid,lock=False):
    row=fetch_one(f'''SELECT RESOURCE_ID,STATUS,CURRENT_VERSION,MODULE_ID FROM {table('RC3A_RESOURCE')}
       WHERE OFFERING_ID=? AND RESOURCE_ID=?'''+(' FOR UPDATE' if lock else ''),(oid,rid))
    if not row:raise NotFoundError('Resource not found.')
    return row


def change(user,offering_id,resource_id,payload,upload=None):
    require_enabled();oid=scope(user,offering_id,edit=True);rid=svc.positive(resource_id,'resource_id')
    if not isinstance(payload,Mapping) or set(payload)-{'action','expected_version','expected_status','file'}:raise ValidationError('Unsupported resource fields.')
    action=payload.get('action'); expected=svc.positive(payload.get('expected_version'),'expected_version')
    if action not in ('version','publish','archive','restore') or (action=='version')!=(upload is not None):
        raise ValidationError('Choose a valid resource action.')
    _record(oid,rid)
    file=_file(upload) if upload is not None else None
    with oracle_transaction():
        _lock_course(user,oid);r=_record(oid,rid,True)
        if int(r['current_version'])!=expected or payload.get('expected_status')!=r['status']:
            raise BusinessRuleError('Resource changed. Refresh before editing.')
        if action=='version':
            if r['status']=='ARCHIVED' or expected>=MAX_VERSIONS:raise BusinessRuleError('Resource cannot accept another version.')
            name,body,digest=file;_quota(oid,len(body));_insert_version(rid,expected+1,user,name,body,digest)
            execute(f'UPDATE {table("RC3A_RESOURCE")} SET CURRENT_VERSION=? WHERE OFFERING_ID=? AND RESOURCE_ID=?',(expected+1,oid,rid))
            log_activity(int(user.user_id),'RESOURCE_VERSION_ADDED',f'course={oid};resource={rid};version={expected+1}')
            return {'current_version':expected+1,'status':r['status']}
        transitions={('DRAFT','publish'):'PUBLISHED',('PUBLISHED','archive'):'ARCHIVED',('DRAFT','archive'):'ARCHIVED',('ARCHIVED','restore'):'DRAFT'}
        status=transitions.get((r['status'],action))
        if not status:raise BusinessRuleError('Resource lifecycle action is not permitted.')
        execute(f'UPDATE {table("RC3A_RESOURCE")} SET STATUS=? WHERE OFFERING_ID=? AND RESOURCE_ID=?',(status,oid,rid))
        log_activity(int(user.user_id),'RESOURCE_STATUS_CHANGED',f'course={oid};resource={rid};status={status}')
    return {'current_version':expected,'status':status}


def history(user,offering_id,resource_id):
    require_enabled();oid=scope(user,offering_id)
    if svc._role(user) not in ('INSTRUCTOR','ADMIN'):raise PermissionDeniedError('Resource history is staff only.')
    rid=svc.positive(resource_id,'resource_id');_record(oid,rid)
    return fetch_all(f'''SELECT VERSION_NO,FILE_NAME,BYTE_COUNT,SHA256_HEX,CREATED_AT FROM {table('RC3A_RESOURCE_VERSION')}
       WHERE RESOURCE_ID=? ORDER BY VERSION_NO DESC FETCH FIRST {MAX_VERSIONS} ROWS ONLY''',(rid,))


def download(user,offering_id,resource_id,version=None):
    require_enabled();oid=scope(user,offering_id);rid=svc.positive(resource_id,'resource_id')
    student=svc._role(user)=='STUDENT'
    if student and version not in (None,''):raise PermissionDeniedError('Students may retrieve only the current released version.')
    filt,params=visible_filter(user,oid)
    version_clause='v.VERSION_NO=r.CURRENT_VERSION';extra=()
    if version not in (None,''):
        version_clause='v.VERSION_NO=?';extra=(svc.positive(version,'version'),)
    row=fetch_one(f'''SELECT v.FILE_NAME,v.BYTE_COUNT,v.SHA256_HEX,v.FILE_BYTES
       FROM {table('RC3A_RESOURCE')} r JOIN {table('RC3A_RESOURCE_VERSION')} v ON v.RESOURCE_ID=r.RESOURCE_ID
       WHERE r.OFFERING_ID=? AND r.RESOURCE_ID=? AND {version_clause} {filt}
       AND v.BYTE_COUNT BETWEEN 1 AND {MAX_FILE_BYTES}''',(oid,rid,*extra,*params))
    if not row:raise NotFoundError('Resource version not available.')
    body=bytes(row['file_bytes'])
    if len(body)!=int(row['byte_count']) or hashlib.sha256(body).hexdigest()!=str(row['sha256_hex']).strip():
        raise BusinessRuleError('Resource integrity check failed.')
    return row['file_name'],body
