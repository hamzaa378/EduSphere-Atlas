"""Phase 18 course pathways, completion, study goals and private notification inbox.

All SQL names are source constants; all values are bound parameters. No quiz answers,
grades or official enrollment state are ever written by this module.
Migration 19 must be applied before these endpoints are enabled.
"""
from datetime import datetime
from decimal import Decimal

from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from database.query import fetch_all, fetch_one, execute
from database.connection import oracle_transaction
from database.schema import object_name as table

from learning.readiness import locked_modules, summarize_path

MAX_MODULES, MAX_LESSONS = 100, 5000


def positive(value, name='id'):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValidationError(f'{name} must be a positive integer.')
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError(f'{name} must be a positive integer.')
    if number < 1 or number > 2_147_483_647 or str(value).strip() != str(number):
        raise ValidationError(f'{name} must be a positive integer.')
    return number


def limited_text(value, name, size, *, optional=False):
    if optional and value is None:
        return ''
    if not isinstance(value, str) or len(value.strip()) > size or (not optional and not value.strip()):
        raise ValidationError(f'{name} must contain {"0" if optional else "1"}–{size} characters.')
    return value.strip()


def _role(user):
    return str(getattr(user, 'role', '')).upper()


def _offering_access(user, offering_id, *, edit=False, student_write=False):
    oid = positive(offering_id, 'offering_id')
    offering = fetch_one(f'SELECT OFFERING_ID,OFFERING_STATUS FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=?', (oid,))
    if not offering:
        raise NotFoundError('Class not found.')
    role = _role(user)
    if edit and role != 'INSTRUCTOR':
        raise PermissionDeniedError('Only an assigned instructor can edit learning modules.')
    if role == 'INSTRUCTOR':
        allowed = bool(user.instructor_id and fetch_one(
            f'SELECT 1 AS OK FROM {table("OFFERING_INSTRUCTOR")} WHERE OFFERING_ID=? AND INSTRUCTOR_ID=?',
            (oid, int(user.instructor_id))))
    elif role == 'STUDENT':
        allowed = bool(user.student_id and fetch_one(
            f'SELECT 1 AS OK FROM {table("ENROLLMENT")} WHERE OFFERING_ID=? AND STUDENT_ID=? AND ENROLLMENT_STATUS IN (\'ENROLLED\',\'COMPLETED\')',
            (oid, int(user.student_id))))
    else:
        allowed = role == 'ADMIN' and not edit
    if not allowed:
        raise PermissionDeniedError('You cannot access this class.')
    if edit and offering['offering_status'] not in ('OPEN', 'PLANNED'):
        raise BusinessRuleError('Course authoring requires an open or planned class.')
    if student_write and offering['offering_status'] != 'OPEN':
        raise BusinessRuleError('Progress changes require an open class.')
    return oid


def _module(module_id, *, lock=False):
    row = fetch_one(f'SELECT MODULE_ID,OFFERING_ID,STATUS,SORT_ORDER,PREREQUISITE_MODULE_ID FROM {table("EDU18_MODULE")} WHERE MODULE_ID=?' + (' FOR UPDATE' if lock else ''),
                    (positive(module_id, 'module_id'),))
    if not row:
        raise NotFoundError('Module not found.')
    return row


def _publish_time(value):
    if value in (None, ''):
        return None
    if not isinstance(value, str):
        raise ValidationError('publish_at must be an ISO date and time.')
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        raise ValidationError('publish_at must be an ISO date and time.')
    if result.tzinfo is not None:
        raise ValidationError('publish_at must be a local class time without a timezone offset.')
    return result


def _prerequisite(offering_id, prerequisite_id, own_order, self_id=None):
    if prerequisite_id in (None, ''):
        return None
    pid = positive(prerequisite_id, 'prerequisite_module_id')
    if self_id is not None and pid == self_id:
        raise ValidationError('A module cannot depend on itself.')
    row = fetch_one(f'SELECT OFFERING_ID,SORT_ORDER FROM {table("EDU18_MODULE")} WHERE MODULE_ID=?', (pid,))
    if not row or int(row['offering_id']) != offering_id or int(row['sort_order']) >= int(own_order):
        raise ValidationError('Prerequisites must be earlier modules in the same class.')
    return pid


def path(user, offering_id):
    oid = _offering_access(user, offering_id)
    student = _role(user) == 'STUDENT'
    modules = fetch_all(f'''SELECT MODULE_ID,OFFERING_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,STATUS,
      SORT_ORDER,PREREQUISITE_MODULE_ID,PUBLISH_AT,CREATED_AT,UPDATED_AT
      FROM {table('EDU18_MODULE')} WHERE OFFERING_ID=?
      {'AND STATUS=\'PUBLISHED\' AND (PUBLISH_AT IS NULL OR PUBLISH_AT<=LOCALTIMESTAMP)' if student else ''}
      ORDER BY SORT_ORDER,MODULE_ID FETCH FIRST {MAX_MODULES+1} ROWS ONLY''', (oid,))
    modules_truncated = len(modules)>MAX_MODULES
    modules = modules[:MAX_MODULES]
    if not modules:
        result={'offering_id': oid, 'modules': [], 'completed_lessons': 0, 'total_lessons': 0,
                'completion_percent': 0, 'is_student': student, 'modules_truncated': False, 'lessons_truncated': False}
        if student:
            from learning.rc2d_progress import progress_details
            result['progress_details']=progress_details(result)
        return result
    ids = [int(m['module_id']) for m in modules]
    placeholders = ','.join('?' for _ in ids)
    lessons = fetch_all(f'''SELECT LESSON_ID,MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER
       FROM {table('EDU18_LESSON')} WHERE MODULE_ID IN ({placeholders})
       ORDER BY MODULE_ID,SORT_ORDER,LESSON_ID FETCH FIRST {MAX_LESSONS+1} ROWS ONLY''', tuple(ids))
    lessons_truncated = len(lessons)>MAX_LESSONS
    incomplete_modules = set()
    if lessons_truncated:
        # Rows ordered by module ID; the overflow module and all later IDs have incomplete coverage.
        boundary = int(lessons[MAX_LESSONS]['module_id'])
        incomplete_modules = {mid for mid in ids if mid>=boundary}
    lessons = lessons[:MAX_LESSONS]
    completed = set()
    if student and lessons:
        rows = fetch_all(f'''SELECT c.LESSON_ID FROM {table('EDU18_COMPLETION')} c
          JOIN {table('EDU18_LESSON')} l ON l.LESSON_ID=c.LESSON_ID
          JOIN {table('EDU18_MODULE')} m ON m.MODULE_ID=l.MODULE_ID
          WHERE c.STUDENT_ID=? AND m.OFFERING_ID=?''', (int(user.student_id), oid))
        completed = {int(r['lesson_id']) for r in rows}
    mapping = {}
    for m in modules:
        m['lessons'] = []
        m['locked'] = False
        m['lessons_truncated'] = int(m['module_id']) in incomplete_modules
        mapping[int(m['module_id'])] = m
    for lesson in lessons:
        mid = int(lesson['module_id'])
        if mid in mapping:
            lesson['completed'] = int(lesson['lesson_id']) in completed
            mapping[mid]['lessons'].append(lesson)
    if student:
        blocked = locked_modules(modules)
        for m in modules:
            m['locked'] = int(m['module_id']) in blocked
            if m['locked']:
                for lesson in m['lessons']:
                    lesson['body'] = ''
                    lesson['resource_path'] = ''
    total = sum(len(m['lessons']) for m in modules)
    done = sum(sum(bool(l.get('completed')) for l in m['lessons']) for m in modules)
    result = {'offering_id': oid, 'modules': modules, 'completed_lessons': done,
            'total_lessons': total, 'completion_percent': round(100 * done / total) if total else 0,
            'is_student': student, 'modules_truncated': modules_truncated, 'lessons_truncated': lessons_truncated}
    if student:
        from learning.rc2d_progress import progress_details
        result['progress_details'] = progress_details(result)
    return result


def delivery_readiness(user, offering_id):
    if _role(user) not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only course staff may inspect delivery readiness.')
    # path enforces assignment/role and returns the authorized offering only.
    return summarize_path(path(user, offering_id))


def create_module(user, offering_id, payload):
    oid = _offering_access(user, offering_id, edit=True)
    payload = payload if isinstance(payload, dict) else {}
    title = limited_text(payload.get('title'), 'title', 160)
    description = limited_text(payload.get('description'), 'description', 2000, optional=True)
    outcome = limited_text(payload.get('outcome_label'), 'outcome_label', 160, optional=True)
    publish_at = _publish_time(payload.get('publish_at'))
    with oracle_transaction():
        # Serialize module creation with clone_module to prevent duplicate sort slots.
        fetch_one(f'SELECT OFFERING_ID FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,))
        row = fetch_one(f'SELECT COUNT(*) AS N,COALESCE(MAX(SORT_ORDER),0) AS LAST_ORDER FROM {table("EDU18_MODULE")} WHERE OFFERING_ID=?', (oid,))
        if int(row['n']) >= MAX_MODULES or int(row['last_order']) > 999999989:
            raise BusinessRuleError('Maximum of 100 course modules or supported order reached.')
        order = int(row['last_order']) + 10
        prereq = _prerequisite(oid, payload.get('prerequisite_module_id'), order)
        execute(f'''INSERT INTO {table('EDU18_MODULE')}
           (OFFERING_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,SORT_ORDER,PREREQUISITE_MODULE_ID,PUBLISH_AT,CREATED_BY_USER_ID)
           VALUES (?,?,?,?,?,?,?,?)''', (oid,title,description,outcome,order,prereq,publish_at,int(user.user_id)))
    return {'created': True}


def _send_module_notifications(offering_id, module_id, title):
    """Insert private inbox items with one SQL statement; caller owns transaction."""
    dedupe=f'MODULE:{int(module_id)}'
    execute(f'''INSERT INTO {table('EDU18_NOTIFICATION')}
       (USER_ID,OFFERING_ID,NOTICE_TYPE,TITLE,BODY,RESOURCE_PATH,DEDUPE_KEY)
       SELECT u.USER_ID, ?, 'MODULE', ?, 'A new learning module is available.', ?, ?
       FROM {table('ENROLLMENT')} e JOIN {table('STUDENT')} s
         ON s.STUDENT_ID=e.STUDENT_ID JOIN {table('LMS_USER')} u
         ON u.USER_ID=s.USER_ID AND u.ROLE='STUDENT' AND u.ACCOUNT_STATUS='ACTIVE'
       WHERE e.OFFERING_ID=? AND e.ENROLLMENT_STATUS='ENROLLED'
         AND NOT EXISTS (SELECT 1 FROM {table('EDU18_NOTIFICATION')} n
           WHERE n.USER_ID=u.USER_ID AND n.DEDUPE_KEY=?)''',
       (offering_id,title[:160],f'/offerings/{offering_id}?tab=path',dedupe,offering_id,dedupe))


def update_module(user, module_id, payload):
    initial = _module(module_id)
    oid = _offering_access(user, initial['offering_id'], edit=True)
    with oracle_transaction():
        current = _module(module_id, lock=True)
        if int(current['offering_id']) != oid:
            raise PermissionDeniedError('Module scope changed.')
        _offering_access(user,oid,edit=True)
        return _update_locked_module(user,module_id,payload,current,oid)


def _update_locked_module(user,module_id,payload,current,oid):
    if not isinstance(payload, dict):
        raise ValidationError('Module update must be an object.')
    if current['status'] == 'PUBLISHED' and ('publish_at' in payload or 'prerequisite_module_id' in payload):
        raise BusinessRuleError('Published module scheduling and prerequisites are fixed to preserve student progress.')
    fields, values = [], []
    for key, column, maximum in (('title','TITLE',160),('description','DESCRIPTION',2000),('outcome_label','OUTCOME_LABEL',160)):
        if key in payload:
            fields.append(f'{column}=?')
            values.append(limited_text(payload[key],key,maximum,optional=key!='title'))
    if 'publish_at' in payload:
        fields.append('PUBLISH_AT=?'); values.append(_publish_time(payload['publish_at']))
    if 'prerequisite_module_id' in payload:
        fields.append('PREREQUISITE_MODULE_ID=?')
        values.append(_prerequisite(oid,payload['prerequisite_module_id'],current['sort_order'],int(current['module_id'])))
    if 'status' in payload:
        status = str(payload['status']).upper()
        if status not in ('DRAFT','PUBLISHED'):
            raise ValidationError('status must be DRAFT or PUBLISHED.')
        if current['status'] == 'PUBLISHED' and status == 'DRAFT':
            raise BusinessRuleError('Published modules cannot be unpublished because this would hide completed work.')
        fields.append('STATUS=?'); values.append(status)
    if not fields:
        raise ValidationError('No supported module fields supplied.')
    fields.append('UPDATED_AT=SYSTIMESTAMP')
    if 'status' in payload and current['status'] == 'DRAFT' and str(payload['status']).upper() == 'PUBLISHED':
        lesson_count = fetch_one(f'SELECT COUNT(*) AS N FROM {table("EDU18_LESSON")} WHERE MODULE_ID=?',
                                 (int(module_id),))
        if int((lesson_count or {}).get('n') or 0) == 0:
            raise BusinessRuleError('Add at least one lesson before publishing.')
        # Atomic update + deduplicated notifications for releases visible now.
        # A future release becomes visible at publish_at; scheduled command delivers its notice.
        with oracle_transaction():
            execute(f'UPDATE {table("EDU18_MODULE")} SET {",".join(fields)} WHERE MODULE_ID=?', (*values,int(module_id)))
            released = fetch_one(f'''SELECT TITLE FROM {table('EDU18_MODULE')}
              WHERE MODULE_ID=? AND STATUS='PUBLISHED'
                AND (PUBLISH_AT IS NULL OR PUBLISH_AT<=LOCALTIMESTAMP)''', (int(module_id),))
            if released:
                _send_module_notifications(oid,int(module_id),str(released['title']))
    else:
        execute(f'UPDATE {table("EDU18_MODULE")} SET {",".join(fields)} WHERE MODULE_ID=?', (*values,int(module_id)))
    return {'updated': True}


def create_lesson(user, module_id, payload):
    m = _module(module_id)
    oid = _offering_access(user, m['offering_id'], edit=True)
    if not isinstance(payload, dict):
        raise ValidationError('Lesson must be an object.')
    title = limited_text(payload.get('title'), 'title', 160)
    body = limited_text(payload.get('body'), 'body', 4000, optional=True)
    resource = _resource_path(payload.get('resource_path'),oid)
    with oracle_transaction():
        # New lessons and lesson-copy share a parent row lock, avoiding duplicate order.
        locked = fetch_one(f'''SELECT MODULE_ID,OFFERING_ID,STATUS FROM {table('EDU18_MODULE')}
            WHERE MODULE_ID=? FOR UPDATE''',(int(module_id),))
        if not locked or int(locked['offering_id']) != oid:
            raise NotFoundError('Module not found in this class.')
        if locked['status'] != 'DRAFT':
            raise BusinessRuleError('Published lessons are immutable. Create a draft module.')
        count = fetch_one(f'''SELECT COUNT(*) AS N,COALESCE(MAX(SORT_ORDER),0) AS LAST_ORDER
            FROM {table('EDU18_LESSON')} WHERE MODULE_ID=?''', (int(module_id),))
        if int(count['n']) >= 50 or int(count['last_order']) > 999999989:
            raise BusinessRuleError('Maximum of 50 lessons or supported order reached.')
        execute(f'''INSERT INTO {table('EDU18_LESSON')}
             (MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,CREATED_BY_USER_ID)
             VALUES (?,?,?,?,?,?)''', (int(module_id),title,body,resource,int(count['last_order'])+10,int(user.user_id)))
    return {'created': True}



def bulk_create_lessons(user, module_id, payload):
    """Atomically add 1–30 lessons to an authorized draft after server validation.

    Preview is read-only; commit rechecks under the same module row lock as
    single-lesson creation and lesson copying. No published content is edited.
    """
    module = _module(module_id)
    oid = _offering_access(user, module['offering_id'], edit=True)
    if not isinstance(payload, dict) or type(payload.get('dry_run', False)) is not bool:
        raise ValidationError('Bulk lesson request must include a valid dry_run flag.')
    items = payload.get('lessons')
    if not isinstance(items, list) or not 1 <= len(items) <= 30:
        raise ValidationError('Supply between 1 and 30 lessons.')
    prepared, keys = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValidationError('Each lesson must be an object.')
        title = limited_text(item.get('title'), 'title', 160)
        body = limited_text(item.get('body'), 'body', 4000, optional=True)
        resource = _resource_path(item.get('resource_path'), oid)
        normalized = title.casefold()
        if normalized in keys:
            raise ValidationError('The import contains duplicate lesson titles.')
        keys.add(normalized)
        prepared.append((title, body, resource))
    dry_run = payload.get('dry_run', False)

    def validate_and_insert():
        locked = fetch_one(f'''SELECT MODULE_ID,OFFERING_ID,STATUS FROM {table('EDU18_MODULE')}
            WHERE MODULE_ID=? {' ' if dry_run else 'FOR UPDATE'}''',(int(module_id),))
        if not locked or int(locked['offering_id']) != oid:
            raise NotFoundError('Module not found in this class.')
        if locked['status'] != 'DRAFT':
            raise BusinessRuleError('Bulk lessons can only be added to unpublished drafts.')
        counts = fetch_one(f'''SELECT COUNT(*) AS N,COALESCE(MAX(SORT_ORDER),0) AS LAST_ORDER
            FROM {table('EDU18_LESSON')} WHERE MODULE_ID=?''',(int(module_id),))
        current = int(counts['n'])
        last = int(counts['last_order'])
        if current + len(prepared) > 50 or last + 10 * len(prepared) > 999999999:
            raise BusinessRuleError('Import exceeds the 50-lesson or ordering limit.')
        existing = fetch_all(f'SELECT TITLE FROM {table("EDU18_LESSON")} WHERE MODULE_ID=?',
                             (int(module_id),))
        existing_keys = {str(row['title']).strip().casefold() for row in existing}
        if keys & existing_keys:
            raise BusinessRuleError('A lesson title already exists in the target module.')
        if not dry_run:
            for index, (title, body, resource) in enumerate(prepared, start=1):
                execute(f'''INSERT INTO {table('EDU18_LESSON')}
                   (MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,CREATED_BY_USER_ID)
                   VALUES (?,?,?,?,?,?)''',
                   (int(module_id),title,body,resource,last + 10*index,int(user.user_id)))
        return {'dry_run':dry_run, 'created':0 if dry_run else len(prepared),
                'valid_count':len(prepared), 'available_slots':50-current,
                'lesson_titles':[title for title,_,_ in prepared]}

    if dry_run:
        return validate_and_insert()
    with oracle_transaction():
        return validate_and_insert()

def _resource_path(raw, offering_id):
    if raw in (None, ''):
        return None
    if not isinstance(raw, str) or len(raw) > 250:
        raise ValidationError('resource_path must be an internal class link.')
    # Fixed link forms only; no external URLs, query injection or cross-offering access.
    allowed = {f'/offerings/{offering_id}?tab={tab}' for tab in
               ('materials','assignments','quizzes','exams','community')}
    if raw not in allowed:
        raise ValidationError('Resource link must target a permitted section of this class.')
    return raw


def update_lesson(user, lesson_id, payload):
    lid = positive(lesson_id, 'lesson_id')
    lesson = fetch_one(f'''SELECT l.LESSON_ID,m.OFFERING_ID,m.STATUS FROM {table('EDU18_LESSON')} l
       JOIN {table('EDU18_MODULE')} m ON m.MODULE_ID=l.MODULE_ID WHERE l.LESSON_ID=?''', (lid,))
    if not lesson:
        raise NotFoundError('Lesson not found.')
    _offering_access(user, lesson['offering_id'], edit=True)
    if lesson['status'] != 'DRAFT':
        raise BusinessRuleError('Published lessons are immutable; prepare a new draft module instead.')
    if not isinstance(payload, dict):
        raise ValidationError('Lesson update must be an object.')
    fields, values = [], []
    for name, col, max_length in [('title','TITLE',160),('body','BODY',4000)]:
        if name in payload:
            fields.append(f'{col}=?')
            values.append(limited_text(payload[name],name,max_length,optional=name=='body'))
    if 'resource_path' in payload:
        fields.append('RESOURCE_PATH=?')
        values.append(_resource_path(payload['resource_path'],int(lesson['offering_id'])))
    if not fields:
        raise ValidationError('No supported lesson fields supplied.')
    fields.append('UPDATED_AT=SYSTIMESTAMP')
    with oracle_transaction():
        # Lock the same parent row used by publishing and lesson creation.
        parent=fetch_one(f'''SELECT m.MODULE_ID,m.OFFERING_ID,m.STATUS FROM {table('EDU18_MODULE')} m
            WHERE m.MODULE_ID=(SELECT l.MODULE_ID FROM {table('EDU18_LESSON')} l WHERE l.LESSON_ID=?) FOR UPDATE''',(lid,))
        if not parent or int(parent['offering_id'])!=int(lesson['offering_id']) or parent['status']!='DRAFT':
            raise BusinessRuleError('Lesson is no longer in an editable draft module.')
        _offering_access(user,parent['offering_id'],edit=True)
        changed=execute(f'UPDATE {table("EDU18_LESSON")} SET {",".join(fields)} WHERE LESSON_ID=? AND MODULE_ID=?', (*values,lid,int(parent['module_id'])))
        if changed!=1:raise BusinessRuleError('Lesson changed before saving.')
    return {'updated':True}


def copy_lesson(user, lesson_id, target_module_id):
    """Copy an instructor-authored lesson into a draft module of the same class."""
    source_id = positive(lesson_id, 'lesson_id')
    target_id = positive(target_module_id, 'target_module_id')
    source = fetch_one(f'''SELECT l.LESSON_ID,m.OFFERING_ID FROM {table('EDU18_LESSON')} l
        JOIN {table('EDU18_MODULE')} m ON m.MODULE_ID=l.MODULE_ID
        WHERE l.LESSON_ID=?''', (source_id,))
    if not source:
        raise NotFoundError('Source lesson not found.')
    oid = _offering_access(user, source['offering_id'], edit=True)
    with oracle_transaction():
        target = fetch_one(f'''SELECT MODULE_ID,OFFERING_ID,STATUS FROM {table('EDU18_MODULE')}
            WHERE MODULE_ID=? FOR UPDATE''', (target_id,))
        if not target or int(target['offering_id']) != oid:
            raise PermissionDeniedError('Cannot copy lessons between classes.')
        if target['status'] != 'DRAFT':
            raise BusinessRuleError('Lessons can only be copied to draft modules.')
        counts = fetch_one(f'''SELECT COUNT(*) AS N,COALESCE(MAX(SORT_ORDER),0) AS LAST_ORDER
            FROM {table('EDU18_LESSON')} WHERE MODULE_ID=?''', (target_id,))
        if int(counts['n']) >= 50:
            raise BusinessRuleError('Target module has reached its 50-lesson limit.')
        changed = execute(f'''INSERT INTO {table('EDU18_LESSON')}
           (MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,CREATED_BY_USER_ID)
           SELECT ?,TITLE,BODY,RESOURCE_PATH,?,? FROM {table('EDU18_LESSON')}
           WHERE LESSON_ID=?''', (target_id, int(counts['last_order'])+10,
                                  int(user.user_id), source_id))
        if changed != 1:
            raise BusinessRuleError('Source lesson no longer exists.')
    return {'copied': True, 'target_module_id': target_id}


def clone_module(user, module_id):
    '''Create an unpublished, independent copy of one module and all its lessons.

    Copying published modules never changes the original or its learners' progress.
    The new copy stays in the SAME offering; no cross-course content transfer.
    '''
    mid = positive(module_id, 'module_id')
    source = _module(mid)
    oid = _offering_access(user, source['offering_id'], edit=True)
    with oracle_transaction():
        # Lock offering so two clone requests cannot select the same sort slot.
        fetch_one(f'SELECT OFFERING_ID FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE', (oid,))
        details = fetch_one(f'''SELECT MODULE_ID,OFFERING_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,
            PREREQUISITE_MODULE_ID FROM {table('EDU18_MODULE')} WHERE MODULE_ID=?''', (mid,))
        if not details or int(details['offering_id']) != oid:
            raise NotFoundError('Module no longer belongs to this class.')
        counts = fetch_one(f'''SELECT COUNT(*) AS N, COALESCE(MAX(SORT_ORDER),0) AS LAST_ORDER
            FROM {table('EDU18_MODULE')} WHERE OFFERING_ID=?''', (oid,))
        if int(counts['n']) >= MAX_MODULES or int(counts['last_order']) > 999999989:
            raise BusinessRuleError('This course cannot accept another module.')
        new_order = int(counts['last_order']) + 10
        title = (str(details['title'])[:153] + ' (Copy)') if len(str(details['title'])) > 153 else str(details['title']) + ' (Copy)'
        execute(f'''INSERT INTO {table('EDU18_MODULE')}
          (OFFERING_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,SORT_ORDER,PREREQUISITE_MODULE_ID,
           STATUS,PUBLISH_AT,CREATED_BY_USER_ID)
          VALUES (?,?,?,?,?,?,'DRAFT',NULL,?)''',
          (oid,title,details['description'],details['outcome_label'],new_order,
           details['prerequisite_module_id'],int(user.user_id)))
        created = fetch_one(f'''SELECT MODULE_ID FROM {table('EDU18_MODULE')}
            WHERE OFFERING_ID=? AND SORT_ORDER=?''',(oid,new_order))
        if not created:
            raise BusinessRuleError('New draft module could not be located.')
        new_mid = int(created['module_id'])
        lesson_count = fetch_one(f'''SELECT COUNT(*) AS N FROM {table('EDU18_LESSON')}
            WHERE MODULE_ID=?''',(mid,))
        execute(f'''INSERT INTO {table('EDU18_LESSON')}
          (MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,CREATED_BY_USER_ID)
          SELECT ?,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,? FROM {table('EDU18_LESSON')}
          WHERE MODULE_ID=?''', (new_mid,int(user.user_id),mid))
    return {'module_id':new_mid,'status':'DRAFT','copied_lessons':int(lesson_count['n'])}


def reorder_lessons(user, module_id, lesson_ids):
    '''Reorder a draft's lessons atomically, using collision-free temporary slots.'''
    m = _module(module_id)
    oid = _offering_access(user,m['offering_id'],edit=True)
    if not isinstance(lesson_ids,list) or len(lesson_ids)>50:
        raise ValidationError('lesson_ids must be an array of up to 50 lesson IDs.')
    ids = [positive(lid,'lesson_id') for lid in lesson_ids]
    if len(set(ids)) != len(ids):
        raise ValidationError('Each lesson may appear only once.')
    mid = int(m['module_id'])
    with oracle_transaction():
        locked = fetch_one(f'''SELECT MODULE_ID,OFFERING_ID,STATUS FROM {table('EDU18_MODULE')}
            WHERE MODULE_ID=? FOR UPDATE''',(mid,))
        if not locked or int(locked['offering_id']) != oid:
            raise NotFoundError('Module not found in this class.')
        if locked['status'] != 'DRAFT':
            raise BusinessRuleError('Published lessons cannot be reordered.')
        rows = fetch_all(f'''SELECT LESSON_ID,SORT_ORDER FROM {table('EDU18_LESSON')}
            WHERE MODULE_ID=? ORDER BY SORT_ORDER,LESSON_ID''',(mid,))
        current = [int(r['lesson_id']) for r in rows]
        if len(ids)!=len(current) or set(ids)!=set(current):
            raise ValidationError('Include each current lesson exactly once, without other lessons.')
        if ids == current:
            return {'reordered':False,'lesson_ids':ids}
        highest = max([int(r['sort_order']) for r in rows], default=0)
        if highest+10*(len(ids)+1)>999999999:
            raise BusinessRuleError('Lesson ordering has reached the supported range.')
        # Two passes avoid collisions with UQ_E18_LESSON_ORDER at every UPDATE.
        for index,lid in enumerate(ids):
            execute(f'''UPDATE {table('EDU18_LESSON')} SET SORT_ORDER=?,UPDATED_AT=SYSTIMESTAMP
                WHERE LESSON_ID=? AND MODULE_ID=?''',(highest+10*(index+1),lid,mid))
        for index,lid in enumerate(ids):
            execute(f'''UPDATE {table('EDU18_LESSON')} SET SORT_ORDER=?,UPDATED_AT=SYSTIMESTAMP
                WHERE LESSON_ID=? AND MODULE_ID=?''',(10*(index+1),lid,mid))
    return {'reordered':True,'lesson_ids':ids}


def read_all_notifications(user):
    """Mark only the authenticated user's messages as read."""
    if not getattr(user, 'user_id', None):
        raise PermissionDeniedError('User must be signed in.')
    changed = execute(f'''UPDATE {table('EDU18_NOTIFICATION')}
        SET IS_READ='Y', READ_AT=SYSTIMESTAMP
        WHERE USER_ID=? AND IS_READ='N' ''', (int(user.user_id),))
    return {'updated': max(0, int(changed or 0))}


def set_completed(user, lesson_id, completed):
    if _role(user) != 'STUDENT' or type(completed) is not bool:
        raise ValidationError('Only students may update completion with a boolean.')
    lid = positive(lesson_id, 'lesson_id')
    location = fetch_one(f'''SELECT l.LESSON_ID,m.OFFERING_ID,m.STATUS FROM {table('EDU18_LESSON')} l
       JOIN {table('EDU18_MODULE')} m ON m.MODULE_ID=l.MODULE_ID WHERE l.LESSON_ID=?''', (lid,))
    if not location:
        raise NotFoundError('Lesson not found.')
    _offering_access(user, location['offering_id'], student_write=True)
    current = path(user, location['offering_id'])
    module = next((m for m in current['modules'] if any(l['lesson_id']==lid for l in m['lessons'])),None)
    if not module or module['locked']:
        raise PermissionDeniedError('Lesson is not yet available or its prerequisites are incomplete.')
    if completed:
        execute(f'''MERGE INTO {table('EDU18_COMPLETION')} c
          USING (SELECT ? AS LESSON_ID,? AS STUDENT_ID FROM DUAL) v
          ON (c.LESSON_ID=v.LESSON_ID AND c.STUDENT_ID=v.STUDENT_ID)
          WHEN NOT MATCHED THEN INSERT (LESSON_ID,STUDENT_ID) VALUES (v.LESSON_ID,v.STUDENT_ID)''',
          (lid,int(user.student_id)))
    else:
        execute(f'DELETE FROM {table("EDU18_COMPLETION")} WHERE LESSON_ID=? AND STUDENT_ID=?',
                (lid,int(user.student_id)))
    return {'completed':completed,'lesson_id':lid}


def goal(user, offering_id):
    if _role(user) != 'STUDENT':
        raise PermissionDeniedError('Study goals belong to students.')
    oid = _offering_access(user, offering_id)
    row = fetch_one(f'SELECT WEEKLY_MINUTES,UPDATED_AT FROM {table("EDU18_STUDY_GOAL")} WHERE STUDENT_ID=? AND OFFERING_ID=?',
                    (int(user.student_id),oid))
    return {'offering_id':oid,'weekly_minutes':int(row['weekly_minutes']) if row else None,'updated_at':row['updated_at'] if row else None}


def set_goal(user, offering_id, weekly_minutes):
    if _role(user) != 'STUDENT':
        raise PermissionDeniedError('Only students may edit study goals.')
    oid = _offering_access(user, offering_id, student_write=True)
    amount = positive(weekly_minutes,'weekly_minutes')
    if amount < 30 or amount > 1800 or amount % 15:
        raise ValidationError('Weekly study goal must be 30–1800 minutes in increments of 15.')
    execute(f'''MERGE INTO {table('EDU18_STUDY_GOAL')} g
        USING (SELECT ? AS STUDENT_ID,? AS OFFERING_ID FROM DUAL) v
        ON (g.STUDENT_ID=v.STUDENT_ID AND g.OFFERING_ID=v.OFFERING_ID)
        WHEN MATCHED THEN UPDATE SET WEEKLY_MINUTES=?, UPDATED_AT=SYSTIMESTAMP
        WHEN NOT MATCHED THEN INSERT (STUDENT_ID,OFFERING_ID,WEEKLY_MINUTES)
            VALUES (v.STUDENT_ID,v.OFFERING_ID,?)''',
        (int(user.student_id),oid,amount,amount))
    return {'offering_id':oid,'weekly_minutes':amount}


def notifications(user, *, unread_only=False, before_id=None, limit=30, search="", kind="ALL"):
    '''Private, bounded cursor-based inbox; unread filters apply in Oracle, not just UI.'''
    if not getattr(user,'user_id',None):
        raise PermissionDeniedError('User must be signed in.')
    if type(unread_only) is not bool:
        raise ValidationError('unread_only must be a boolean.')
    page_size = positive(limit,'limit')
    if page_size > 50:
        raise ValidationError('Maximum notification page size is 50.')
    cursor = positive(before_id,'before_id') if before_id is not None else None
    clauses=['USER_ID=?']
    params=[int(user.user_id)]
    if unread_only:
        clauses.append("IS_READ='N'")
    if not isinstance(search,str) or len(search)>160 or any(ord(c)<32 for c in search):
        raise ValidationError('Invalid notification search.')
    if not isinstance(kind,str) or len(kind)>40 or not kind.isascii() or not kind.replace('_','').isalnum():
        raise ValidationError('Invalid notification type.')
    if search.strip():
        q=search.strip().lower()
        clauses.append('(INSTR(LOWER(TITLE),?)>0 OR INSTR(LOWER(BODY),?)>0 OR INSTR(LOWER(NOTICE_TYPE),?)>0)')
        params.extend((q,q,q))
    if kind!='ALL':
        clauses.append('NOTICE_TYPE=?')
        params.append(kind)
    if cursor is not None:
        clauses.append('NOTIFICATION_ID < ?')
        params.append(cursor)
    rows=fetch_all(f'''SELECT NOTIFICATION_ID,NOTICE_TYPE,TITLE,BODY,RESOURCE_PATH,
        OFFERING_ID,IS_READ,CREATED_AT FROM {table('EDU18_NOTIFICATION')}
        WHERE {' AND '.join(clauses)} ORDER BY NOTIFICATION_ID DESC
        FETCH FIRST {page_size+1} ROWS ONLY''',tuple(params))
    has_more=len(rows)>page_size
    page=rows[:page_size]
    count=fetch_one(f'''SELECT COUNT(*) AS N FROM {table('EDU18_NOTIFICATION')}
        WHERE USER_ID=? AND IS_READ='N' ''',(int(user.user_id),))
    return {'items':page,'unread':int((count or {}).get('n') or 0),
            'has_more':has_more,
            'next_cursor':int(page[-1]['notification_id']) if has_more and page else None}


def read_notification(user, notification_id):
    nid=positive(notification_id,'notification_id')
    changed=execute(f'''UPDATE {table('EDU18_NOTIFICATION')} SET IS_READ='Y', READ_AT=SYSTIMESTAMP
        WHERE NOTIFICATION_ID=? AND USER_ID=? AND IS_READ='N' ''',(nid,int(user.user_id)))
    # An already-read notification is allowed, but another user's is never exposed.
    exists=fetch_one(f'SELECT NOTIFICATION_ID FROM {table("EDU18_NOTIFICATION")} WHERE NOTIFICATION_ID=? AND USER_ID=?',
                     (nid,int(user.user_id)))
    if not exists:
        raise NotFoundError('Notification not found.')
    return {'notification_id':nid,'is_read':True}


def dashboard(user):
    if _role(user) != 'STUDENT':
        raise PermissionDeniedError('Student dashboard is private.')
    student_id=int(user.student_id)
    rows=fetch_all(f'''SELECT co.OFFERING_ID,c.COURSE_CODE,c.COURSE_NAME,
        g.WEEKLY_MINUTES,
        COUNT(DISTINCT CASE WHEN m.STATUS='PUBLISHED'
             AND (m.PUBLISH_AT IS NULL OR m.PUBLISH_AT<=LOCALTIMESTAMP) THEN l.LESSON_ID END) AS TOTAL_LESSONS,
        COUNT(DISTINCT CASE WHEN m.STATUS='PUBLISHED'
             AND (m.PUBLISH_AT IS NULL OR m.PUBLISH_AT<=LOCALTIMESTAMP) THEN p.LESSON_ID END) AS COMPLETED_LESSONS
       FROM {table('ENROLLMENT')} e
       JOIN {table('COURSE_OFFERING')} co ON co.OFFERING_ID=e.OFFERING_ID
       JOIN {table('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
       LEFT JOIN {table('EDU18_STUDY_GOAL')} g ON g.OFFERING_ID=co.OFFERING_ID AND g.STUDENT_ID=e.STUDENT_ID
       LEFT JOIN {table('EDU18_MODULE')} m ON m.OFFERING_ID=co.OFFERING_ID
       LEFT JOIN {table('EDU18_LESSON')} l ON l.MODULE_ID=m.MODULE_ID
       LEFT JOIN {table('EDU18_COMPLETION')} p ON p.LESSON_ID=l.LESSON_ID AND p.STUDENT_ID=e.STUDENT_ID
       WHERE e.STUDENT_ID=? AND e.ENROLLMENT_STATUS='ENROLLED'
       GROUP BY co.OFFERING_ID,c.COURSE_CODE,c.COURSE_NAME,g.WEEKLY_MINUTES
       ORDER BY c.COURSE_CODE, co.OFFERING_ID FETCH FIRST 101 ROWS ONLY''', (student_id,))
    truncated=len(rows)>100
    rows=rows[:100]
    for row in rows:
        total=int(row.get('total_lessons') or 0)
        done=int(row.get('completed_lessons') or 0)
        if not 0 <= done <= total:
            raise BusinessRuleError('Inconsistent lesson completion counts.')
        row['total_lessons']=total
        row['completed_lessons']=done
        row['completion_percent']=round(done*100/total) if total else 0
    return {'courses':rows,'total_courses':len(rows),'truncated':truncated}


def progress_report(user, offering_id):
    """Staff-only cohort outcome coverage and privacy-aware completion summary.

    Completion is self-reported, not a grade or an individual risk score.
    Small cohorts must not expose learner completion counts or percentages.
    """
    if _role(user) not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only staff may view aggregated course progress.')
    oid = _offering_access(user, offering_id)
    learners = fetch_one(f'''SELECT COUNT(*) AS N FROM {table('ENROLLMENT')}
        WHERE OFFERING_ID=? AND ENROLLMENT_STATUS='ENROLLED' ''',(oid,))
    count = int((learners or {}).get('n') or 0)
    privacy_minimum = 5
    suppressed = count < privacy_minimum
    modules = fetch_all(f'''SELECT m.MODULE_ID,m.TITLE,m.STATUS,m.OUTCOME_LABEL,
       COUNT(DISTINCT l.LESSON_ID) AS TOTAL_LESSONS,
       COUNT(p.LESSON_ID) AS COMPLETED_LEARNER_LESSONS
       FROM {table('EDU18_MODULE')} m
       LEFT JOIN {table('EDU18_LESSON')} l ON l.MODULE_ID=m.MODULE_ID
       LEFT JOIN {table('EDU18_COMPLETION')} p ON p.LESSON_ID=l.LESSON_ID
          AND p.STUDENT_ID IN (SELECT e.STUDENT_ID FROM {table('ENROLLMENT')} e
                               WHERE e.OFFERING_ID=? AND e.ENROLLMENT_STATUS='ENROLLED')
       WHERE m.OFFERING_ID=?
       GROUP BY m.MODULE_ID,m.TITLE,m.STATUS,m.OUTCOME_LABEL,m.SORT_ORDER
       ORDER BY m.SORT_ORDER FETCH FIRST 100 ROWS ONLY''',(oid,oid))
    total_possible, total_completed = 0, 0
    for m in modules:
        possible = count * int(m.get('total_lessons') or 0)
        completed = int(m.get('completed_learner_lessons') or 0)
        if m.get('status') == 'PUBLISHED':
            total_possible += possible
            total_completed += completed
        m['privacy_suppressed'] = suppressed
        m['completion_rate'] = None if suppressed or not possible else round(100 * completed / possible, 1)
        if suppressed:
            m['completed_learner_lessons'] = None
    published = [m for m in modules if m.get('status') == 'PUBLISHED']
    outcome_count = sum(bool(str(m.get('outcome_label') or '').strip()) for m in published)
    return {'offering_id': oid, 'enrolled_students': count, 'modules': modules,
            'privacy_suppressed': suppressed, 'privacy_minimum': privacy_minimum,
            'published_modules': len(published), 'published_outcomes': outcome_count,
            'missing_outcomes': len(published) - outcome_count,
            'overall_completion_rate': None if suppressed or not total_possible
               else round(100 * total_completed / total_possible, 1),
            'interpretation': 'Lesson completion is self-reported; not a grade or achievement prediction.'}

def copy_learning_path(user, target_offering_id, payload):
    """Copy authorized course learning content to an EMPTY teaching class, as drafts.

    Does not clone official assessments, enrollment, marks, question banks, grades,
    grading scheme, attendance, or links back to the source class. Atomic on commit.
    """
    if _role(user) != 'INSTRUCTOR' or not isinstance(payload,dict) or type(payload.get('dry_run', False)) is not bool:
        raise PermissionDeniedError('Only an assigned instructor may copy learning content.')
    source=_offering_access(user,payload.get('source_offering_id'))
    target=_offering_access(user,target_offering_id,edit=True)
    if source==target:
        raise ValidationError('Choose a different destination class.')
    dry=payload.get('dry_run',False)

    def inspect():
        existing=fetch_one(f'SELECT COUNT(*) AS N FROM {table("EDU18_MODULE")} WHERE OFFERING_ID=?',(target,))
        if int((existing or {}).get('n') or 0):
            raise BusinessRuleError('Destination already contains learning modules. Use an empty class to avoid accidental duplication.')
        modules=fetch_all(f'''SELECT MODULE_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,PREREQUISITE_MODULE_ID,SORT_ORDER
            FROM {table('EDU18_MODULE')} WHERE OFFERING_ID=? ORDER BY SORT_ORDER,MODULE_ID
            FETCH FIRST {MAX_MODULES+1} ROWS ONLY''',(source,))
        if not modules: raise BusinessRuleError('Source class has no learning modules to reuse.')
        if len(modules)>MAX_MODULES: raise BusinessRuleError('Source exceeds the module limit.')
        ids=[int(m['module_id']) for m in modules]
        marks=','.join('?' for _ in ids)
        lessons=fetch_all(f'''SELECT l.MODULE_ID,l.TITLE,l.BODY,l.SORT_ORDER FROM {table('EDU18_LESSON')} l
            WHERE l.MODULE_ID IN ({marks}) ORDER BY l.MODULE_ID,l.SORT_ORDER,l.LESSON_ID
            FETCH FIRST {MAX_LESSONS+1} ROWS ONLY''',tuple(ids))
        if len(lessons)>MAX_LESSONS: raise BusinessRuleError('Source exceeds the lesson limit.')
        counts={};by_module={i:[] for i in ids}
        for row in lessons:
            key=int(row['module_id']);counts[key]=counts.get(key,0)+1
            if counts[key]>50: raise BusinessRuleError('A source module exceeds the 50-lesson limit.')
            by_module[key].append(row)
        return modules,lessons,by_module
    if dry:
        modules,lessons,_=inspect()
        return {'dry_run':True,'module_count':len(modules),'lesson_count':len(lessons),'destination_offering_id':target,
            'note':'Commit creates independent draft modules and lessons; source-class resource links are cleared.'}
    with oracle_transaction():
        # Serialize destination writes with create_module/clone_module.
        fetch_one(f'SELECT OFFERING_ID FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(target,))
        _offering_access(user,source)
        _offering_access(user,target,edit=True)
        modules,lessons,by_module=inspect()
        new_by_old={}
        for index,module in enumerate(modules):
            oldid=int(module['module_id']);oldpre=module['prerequisite_module_id']
            pre=new_by_old.get(int(oldpre)) if oldpre else None
            if oldpre and not pre:raise BusinessRuleError('Source prerequisite order is inconsistent.')
            order=(index+1)*10
            execute(f'''INSERT INTO {table('EDU18_MODULE')}
              (OFFERING_ID,TITLE,DESCRIPTION,OUTCOME_LABEL,SORT_ORDER,PREREQUISITE_MODULE_ID,
               STATUS,PUBLISH_AT,CREATED_BY_USER_ID) VALUES (?,?,?,?,?,?,'DRAFT',NULL,?)''',
                (target,module['title'],module['description'],module['outcome_label'],order,pre,int(user.user_id)))
            row=fetch_one(f'''SELECT MODULE_ID FROM {table('EDU18_MODULE')}
              WHERE OFFERING_ID=? AND SORT_ORDER=?''',(target,order))
            if not row:raise BusinessRuleError('Could not retrieve a newly created module.')
            fresh=int(row['module_id']);new_by_old[oldid]=fresh
            for lesson_index,lesson in enumerate(by_module[oldid]):
                execute(f'''INSERT INTO {table('EDU18_LESSON')}
                   (MODULE_ID,TITLE,BODY,RESOURCE_PATH,SORT_ORDER,CREATED_BY_USER_ID)
                   VALUES (?,?,?,NULL,?,?)''',
                   (fresh,lesson['title'],lesson['body'],(lesson_index+1)*10,int(user.user_id)))
    return {'dry_run':False,'created_modules':len(modules),'created_lessons':len(lessons),
      'destination_offering_id':target,'status':'DRAFT'}
