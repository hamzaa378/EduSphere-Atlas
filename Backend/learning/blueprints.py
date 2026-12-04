"""Phase 25 safe, empty-class, atomic instructor learning-path blueprint import.

Intentionally excludes official assessments, links, grades, enrollments, student
records and notification state. Uses existing Migration 21 tables exclusively.
"""
from core.exceptions import ValidationError, PermissionDeniedError, BusinessRuleError
from database.connection import oracle_transaction
from database.query import fetch_one, execute
from database.schema import object_name as table
from .services import _role, _offering_access, limited_text, MAX_MODULES, MAX_LESSONS


def validate_blueprint(payload):
    if not isinstance(payload, dict) or type(payload.get('dry_run')) is not bool:
        raise ValidationError('A boolean dry_run flag and JSON blueprint are required.')
    blueprint=payload.get('blueprint')
    if not isinstance(blueprint,dict) or set(blueprint) != {'format','modules'} or blueprint['format']!='edusphere-learning-blueprint-v1':
        raise ValidationError('Unrecognized blueprint format.')
    modules=blueprint['modules']
    if not isinstance(modules,list) or not modules or len(modules)>MAX_MODULES:
        raise ValidationError('Blueprint must contain 1–100 modules.')
    prepared=[];titles=set();total=0
    for index,item in enumerate(modules):
        if not isinstance(item,dict) or set(item)-{'title','description','outcome_label','prerequisite_index','lessons'}:
            raise ValidationError('Module contains unsupported fields.')
        title=limited_text(item.get('title'),'module title',160)
        description=limited_text(item.get('description',''),'description',2000,optional=True)
        outcome=limited_text(item.get('outcome_label',''),'outcome_label',160,optional=True)
        key=title.casefold()
        if key in titles:raise ValidationError('Blueprint module titles must be unique.')
        titles.add(key)
        prerequisite=item.get('prerequisite_index')
        if prerequisite is not None and (type(prerequisite) is not int or prerequisite<0 or prerequisite>=index):
            raise ValidationError('Prerequisites must refer to an earlier module index.')
        lessons=item.get('lessons')
        if not isinstance(lessons,list) or len(lessons)>50:
            raise ValidationError('Each module may contain up to 50 lessons.')
        prepared_lessons=[];lesson_keys=set()
        for lesson in lessons:
            if not isinstance(lesson,dict) or set(lesson)-{'title','body'}:
                raise ValidationError('Lesson contains unsupported fields.')
            lt=limited_text(lesson.get('title'),'lesson title',160)
            body=limited_text(lesson.get('body',''),'lesson body',4000,optional=True)
            if lt.casefold() in lesson_keys:raise ValidationError('Duplicate lesson title within module.')
            lesson_keys.add(lt.casefold());prepared_lessons.append((lt,body))
        total+=len(prepared_lessons)
        if total>MAX_LESSONS:raise ValidationError('Blueprint exceeds the lesson limit.')
        prepared.append((title,description,outcome,prerequisite,prepared_lessons))
    return prepared,total


def import_blueprint(user,offering_id,payload):
    if _role(user)!='INSTRUCTOR':raise PermissionDeniedError('Only instructors may import learning content.')
    oid=_offering_access(user,offering_id,edit=True)
    prepared,total=validate_blueprint(payload)
    dry_run=payload['dry_run']
    def ensure_empty():
        count=fetch_one(f'SELECT COUNT(*) AS N FROM {table("EDU18_MODULE")} WHERE OFFERING_ID=?',(oid,))
        if int((count or {}).get('n') or 0):
            raise BusinessRuleError('Destination must contain no learning modules. Nothing was imported.')
    if dry_run:
        ensure_empty()
        return {'dry_run':True,'module_count':len(prepared),'lesson_count':total,'note':'Creates new draft modules; course-specific links and grading data are excluded.'}
    with oracle_transaction():
        fetch_one(f'SELECT OFFERING_ID FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,))
        _offering_access(user,oid,edit=True)
        ensure_empty()
        created=[]
        for index,(title,desc,outcome,pre,lessons) in enumerate(prepared):
            order=(index+1)*10
            prev=created[pre] if pre is not None else None
            execute(f'''INSERT INTO {table('EDU18_MODULE')}
                (OFFERING_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,SORT_ORDER,PREREQUISITE_MODULE_ID,
                STATUS,PUBLISH_AT,CREATED_BY_USER_ID)
                VALUES (?,?,?,?,?,?,'DRAFT',NULL,?)''',
                (oid,title,desc,outcome,order,prev,int(user.user_id)))
            row=fetch_one(f'''SELECT MODULE_ID FROM {table('EDU18_MODULE')}
                WHERE OFFERING_ID=? AND SORT_ORDER=?''',(oid,order))
            if not row:raise BusinessRuleError('Could not retrieve imported module.')
            new_id=int(row['module_id']);created.append(new_id)
            for position,(lt,body) in enumerate(lessons,start=1):
                execute(f'''INSERT INTO {table('EDU18_LESSON')}
                   (MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,CREATED_BY_USER_ID)
                   VALUES (?,?,?,NULL,?,?)''',
                   (new_id,lt,body,position*10,int(user.user_id)))
    return {'dry_run':False,'created_modules':len(prepared),'created_lessons':total,'status':'DRAFT'}
