"""Instructor-only new-learner preview and portable template export."""
from datetime import datetime
import json
from core.exceptions import PermissionDeniedError, BusinessRuleError
from database.query import fetch_one
from . import services as svc
from .blueprints import validate_blueprint
from .readiness import locked_modules


def _staff_path(user,oid):
    if svc._role(user)!='INSTRUCTOR':raise PermissionDeniedError('Only assigned instructors may preview teaching content.')
    result=svc.path(user,oid)
    if result.get('modules_truncated') or result.get('lessons_truncated'):
        raise BusinessRuleError('Incomplete course path cannot be exported or simulated.')
    return result


def export_template(user,oid):
    p=_staff_path(user,oid);modules=p['modules']; indexes={int(m['module_id']):i for i,m in enumerate(modules)}
    result={'format':'edusphere-learning-blueprint-v1','modules':[]}
    for i,m in enumerate(modules):
        raw=m.get('prerequisite_module_id');pre=indexes.get(int(raw)) if raw is not None else None
        if raw is not None and (pre is None or pre>=i):raise BusinessRuleError('Invalid prerequisite order.')
        result['modules'].append({'title':m['title'],'description':m.get('description') or '',
            'outcome_label':m.get('outcome_label') or '', 'prerequisite_index':pre,
            'lessons':[{'title':l['title'],'body':l.get('body') or ''} for l in m['lessons']]})
    validate_blueprint({'dry_run':True,'blueprint':result})
    if len(json.dumps(result,ensure_ascii=False,indent=2).encode('utf-8'))>220000:raise BusinessRuleError('Portable template exceeds 220 KB; use authorized course-copy workflow instead.')
    return result


def new_learner_preview(user,oid):
    p=_staff_path(user,oid)
    now=fetch_one('SELECT LOCALTIMESTAMP AS NOW_AT FROM DUAL')['now_at']
    if not isinstance(now,datetime):raise BusinessRuleError('Database clock unavailable.')
    modules=[]
    for m in p['modules']:
        when=m.get('publish_at')
        if m['status']!='PUBLISHED' or (when is not None and when>now):continue
        modules.append({'module_id':int(m['module_id']),'title':m['title'],
            'prerequisite_module_id':m.get('prerequisite_module_id'),
            'lessons':[{'lesson_id':int(l['lesson_id']),'title':l['title'],'completed':False} for l in m['lessons']]})
    blocked=locked_modules(modules)
    return {'modules':[{'title':m['title'],'locked':m['module_id'] in blocked,
        'lesson_count':len(m['lessons']),'lesson_titles':[] if m['module_id'] in blocked else [l['title'] for l in m['lessons']]}
        for m in modules], 'simulation':'New learner with no recorded completion; no actual student identity or progress used.'}
