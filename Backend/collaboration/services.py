"""Phase 15 collaboration services.

No direct changes to student marks or the legacy assignment submission service.
All writes are authorized server-side; teams are for PRACTICE assignments only.
"""
from database.query import fetch_one, fetch_all, execute
from database.connection import oracle_transaction
from database.schema import object_name as table
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from decimal import Decimal, InvalidOperation


def positive(value, name='id'):
    if isinstance(value, bool):
        raise ValidationError(f'{name} must be a positive integer.')
    try:
        integer = int(value)
    except (ValueError, TypeError, OverflowError):
        raise ValidationError(f'{name} must be a positive integer.')
    if integer < 1 or str(value).strip() != str(integer):
        raise ValidationError(f'{name} must be a positive integer.')
    return integer


def content(value, name, limit, required=True):
    if not isinstance(value, str):
        raise ValidationError(f'{name} must be text.')
    clean = value.strip()
    if (required and not clean) or len(clean) > limit:
        raise ValidationError(f'{name} must contain 1–{limit} characters.' if required else f'{name} must not exceed {limit} characters.')
    return clean


def role(user):
    return str(getattr(user, 'role', '')).upper()


def offering_access(user, offering_id, write=False, instructor=False):
    offering_id = positive(offering_id, 'offering_id')
    offering = fetch_one(f'SELECT OFFERING_ID, OFFERING_STATUS FROM {table("COURSE_OFFERING")} WHERE OFFERING_ID=?', (offering_id,))
    if not offering:
        raise NotFoundError('Class not found.')
    if instructor and role(user) != 'INSTRUCTOR':
        raise PermissionDeniedError('Only an assigned instructor can change this resource.')
    if role(user) == 'INSTRUCTOR':
        granted = fetch_one(f'''SELECT 1 AS OK FROM {table("OFFERING_INSTRUCTOR")}
            WHERE OFFERING_ID=? AND INSTRUCTOR_ID=?''', (offering_id, user.instructor_id)) if user.instructor_id else None
    elif role(user) == 'STUDENT':
        statuses = "'ENROLLED'" if write else "'ENROLLED','COMPLETED'"
        granted = fetch_one(f'''SELECT 1 AS OK FROM {table('ENROLLMENT')}
          WHERE OFFERING_ID=? AND STUDENT_ID=? AND ENROLLMENT_STATUS IN ({statuses})''',
          (offering_id, user.student_id)) if user.student_id else None
    elif role(user) == 'ADMIN' and not instructor:
        granted = True
    else:
        granted = None
    if not granted:
        raise PermissionDeniedError('You do not have access to this class.')
    if write and offering['offering_status'] != 'OPEN' and (role(user) == 'STUDENT' or instructor):
        raise BusinessRuleError('New contributions require an open class.')
    return offering


def _post_columns():
    return """p.POST_ID, p.OFFERING_ID, p.PARENT_POST_ID, p.POST_KIND,
      p.TITLE, p.BODY, p.POST_STATUS, p.CREATED_AT, p.AUTHOR_USER_ID, u.USERNAME AS AUTHOR_NAME"""


def _topic_page(offering_id, before=None):
    offering_id = positive(offering_id, 'offering_id')
    boundary = '' if before is None else ' AND p.POST_ID < ?'
    params = (offering_id,) if before is None else (offering_id, positive(before, 'before'))
    rows = fetch_all(f'''SELECT {_post_columns()},
      (SELECT COUNT(*) FROM {table('EDU15_POST')} r WHERE r.OFFERING_ID=p.OFFERING_ID
       AND r.PARENT_POST_ID=p.POST_ID) AS REPLY_COUNT
      FROM {table('EDU15_POST')} p JOIN {table('LMS_USER')} u ON u.USER_ID=p.AUTHOR_USER_ID
      WHERE p.OFFERING_ID=? AND p.PARENT_POST_ID IS NULL{boundary}
      ORDER BY p.POST_ID DESC FETCH FIRST 51 ROWS ONLY''', params)
    page = rows[:50]
    return {'topics': page, 'next_before': int(page[-1]['post_id']) if len(rows)>50 else None}


def _annotate_read_status(user,offering_id,rows):
    from collaboration.rc2d_topics import annotate
    annotate(user,offering_id,rows)


def topic_page(user, offering_id, before=None):
    offering_access(user, offering_id)
    page=_topic_page(offering_id, before)
    _annotate_read_status(user,offering_id,page['topics'])
    return page


def search_topics(user, offering_id, *, query='', kind='ALL', status='ALL', order='newest', unanswered=False, cursor=None):
    """Search authorized root topics and all their direct replies, not just the loaded preview."""
    offering_access(user, offering_id)
    oid = positive(offering_id, 'offering_id')
    if not isinstance(query, str) or len(query)>160 or any(ord(c)<32 for c in query):
        raise ValidationError('Search must contain at most 160 printable characters.')
    if kind not in ('ALL','DISCUSSION','QNA') or status not in ('ALL','OPEN','RESOLVED','LOCKED'):
        raise ValidationError('Invalid discussion filter.')
    if order not in ('newest','oldest') or type(unanswered) is not bool:
        raise ValidationError('Invalid discussion order or unanswered filter.')
    clauses = ['p.OFFERING_ID=?','p.PARENT_POST_ID IS NULL']
    params = [oid]
    if kind != 'ALL':
        clauses.append('p.POST_KIND=?'); params.append(kind)
    if status != 'ALL':
        clauses.append('p.POST_STATUS=?'); params.append(status)
    reply_scope = 'r.OFFERING_ID=p.OFFERING_ID AND r.PARENT_POST_ID=p.POST_ID'
    if unanswered:
        clauses.extend(["p.POST_KIND='QNA'", "p.POST_STATUS='OPEN'", f"NOT EXISTS (SELECT 1 FROM {table('EDU15_POST')} r WHERE {reply_scope})"])
    term = query.strip()
    if term:
        # INSTR treats percent, underscore and quotes literally; all user text is bound.
        clauses.append(f'''(INSTR(LOWER(p.TITLE),LOWER(?))>0 OR INSTR(LOWER(p.BODY),LOWER(?))>0
          OR INSTR(LOWER(u.USERNAME),LOWER(?))>0 OR EXISTS (
            SELECT 1 FROM {table('EDU15_POST')} r JOIN {table('LMS_USER')} ru ON ru.USER_ID=r.AUTHOR_USER_ID
            WHERE {reply_scope} AND (INSTR(LOWER(r.BODY),LOWER(?))>0 OR INSTR(LOWER(ru.USERNAME),LOWER(?))>0)))''')
        params.extend([term]*5)
    direction, operator = ('ASC','>') if order=='oldest' else ('DESC','<')
    if cursor is not None:
        clauses.append(f'p.POST_ID {operator} ?'); params.append(positive(cursor,'cursor'))
    rows = fetch_all(f'''SELECT {_post_columns()},
        (SELECT COUNT(*) FROM {table('EDU15_POST')} r WHERE {reply_scope}) AS REPLY_COUNT
        FROM {table('EDU15_POST')} p JOIN {table('LMS_USER')} u ON u.USER_ID=p.AUTHOR_USER_ID
        WHERE {' AND '.join(clauses)} ORDER BY p.POST_ID {direction} FETCH FIRST 51 ROWS ONLY''', tuple(params))
    page = rows[:50]
    _annotate_read_status(user,oid,page)
    return {'topics':page,'next_cursor':int(page[-1]['post_id']) if len(rows)>50 else None}


def post_overview(user, offering_id):
    offering_access(user, offering_id)
    page = _topic_page(offering_id)
    ids = [positive(str(row['post_id']), 'post_id') for row in page['topics']]
    replies = []
    if ids:
        binds = ','.join('?' for _ in ids)
        replies = fetch_all(f'''SELECT {_post_columns()}
          FROM {table('EDU15_POST')} p JOIN {table('LMS_USER')} u ON u.USER_ID=p.AUTHOR_USER_ID
          WHERE p.OFFERING_ID=? AND p.PARENT_POST_ID IN ({binds})
          ORDER BY p.POST_ID DESC FETCH FIRST 200 ROWS ONLY''', (positive(offering_id), *ids))
    _annotate_read_status(user,offering_id,page['topics'])
    return {'posts': page['topics'] + replies, 'next_topic_before': page['next_before']}


def post_list(user, offering_id):
    return post_overview(user, offering_id)['posts']


def thread_page(user, offering_id, post_id, after=None):
    offering_access(user, offering_id)
    offering_id, post_id = positive(offering_id), positive(post_id)
    root = fetch_one(f'''SELECT POST_ID FROM {table('EDU15_POST')}
        WHERE OFFERING_ID=? AND POST_ID=? AND PARENT_POST_ID IS NULL''', (offering_id, post_id))
    if not root:
        raise NotFoundError('Discussion topic not found in this class.')
    boundary = '' if after is None else ' AND p.POST_ID > ?'
    params = (offering_id, post_id) if after is None else (offering_id, post_id, positive(after, 'after'))
    rows = fetch_all(f'''SELECT {_post_columns()}
      FROM {table('EDU15_POST')} p JOIN {table('LMS_USER')} u ON u.USER_ID=p.AUTHOR_USER_ID
      WHERE p.OFFERING_ID=? AND p.PARENT_POST_ID=?{boundary}
      ORDER BY p.POST_ID ASC FETCH FIRST 51 ROWS ONLY''', params)
    page = rows[:50]
    return {'replies': page, 'next_after': int(page[-1]['post_id']) if len(rows)>50 else None}


def create_post(user, offering_id, payload):
    offering_access(user, offering_id, write=True)
    with oracle_transaction():
        if not isinstance(payload,dict):raise ValidationError('Discussion payload must be an object.')
        peer=payload.get('peer_feedback',False)
        if type(peer) is not bool:raise ValidationError('Invalid peer feedback option.')
        parent = payload.get('parent_post_id')
        if parent == '':
            parent = None
        if parent not in (None, ''):
            parent = positive(parent, 'parent_post_id')
            root = fetch_one(f'''SELECT POST_ID, PARENT_POST_ID, POST_KIND, POST_STATUS, AUTHOR_USER_ID
                FROM {table('EDU15_POST')} WHERE POST_ID=? AND OFFERING_ID=? FOR UPDATE''', (parent, positive(offering_id)))
            if not root or root['parent_post_id'] is not None:
                raise ValidationError('Replies must belong to a topic in this class.')
            if root['post_status'] == 'LOCKED':
                raise BusinessRuleError('This topic is locked.')
            if peer and (role(user)!='STUDENT' or root['post_kind']!='DISCUSSION' or int(root['author_user_id'])==int(user.user_id)):
                raise PermissionDeniedError('Peer feedback requires another participant’s public discussion.')
            kind = root['post_kind']
            title = None
        else:
            if peer:raise ValidationError('Peer feedback must reply to a public discussion.')
            kind = str(payload.get('post_kind') or 'DISCUSSION').upper()
            if kind not in ('DISCUSSION', 'QNA'):
                raise ValidationError('post_kind must be DISCUSSION or QNA.')
            title = content(payload.get('title'), 'title', 160)
        body = content(payload.get('body'), 'body', 3980 if peer else 4000)
        if peer:body='Peer feedback: '+body
        quota=fetch_one(f'''SELECT COUNT(*) AS N FROM {table('EDU15_POST')}
             WHERE OFFERING_ID=? AND AUTHOR_USER_ID=? AND CREATED_AT > SYSTIMESTAMP - INTERVAL '1' DAY''',
             (positive(offering_id),user.user_id))
        if quota and quota['n'] >= 50:
            raise BusinessRuleError('Daily discussion contribution limit reached.')
        execute(f'''INSERT INTO {table('EDU15_POST')}
          (OFFERING_ID, AUTHOR_USER_ID, PARENT_POST_ID, POST_KIND, TITLE, BODY)
          VALUES (?, ?, ?, ?, ?, ?)''', (positive(offering_id), user.user_id, parent, kind, title, body))
    return {'created': True}


def set_topic_status(user, post_id, status):
    status = str(status or '').upper()
    if status not in ('OPEN', 'RESOLVED', 'LOCKED'):
        raise ValidationError('Invalid topic status.')
    pid=positive(post_id)
    root=fetch_one(f'''SELECT OFFERING_ID,PARENT_POST_ID FROM {table('EDU15_POST')} WHERE POST_ID=?''',(pid,))
    if not root or root['parent_post_id'] is not None:raise NotFoundError('Discussion topic not found.')
    offering_access(user,root['offering_id'],instructor=True)
    with oracle_transaction():
        locked=fetch_one(f'''SELECT OFFERING_ID,PARENT_POST_ID,POST_STATUS FROM {table('EDU15_POST')} WHERE POST_ID=? AND OFFERING_ID=? FOR UPDATE''',(pid,root['offering_id']))
        if not locked or locked['parent_post_id'] is not None:raise NotFoundError('Discussion topic not found.')
        offering_access(user,locked['offering_id'],instructor=True)
        if locked['post_status']!=status:
            changed=execute(f'''UPDATE {table('EDU15_POST')} SET POST_STATUS=?,UPDATED_AT=SYSTIMESTAMP WHERE POST_ID=? AND OFFERING_ID=? AND PARENT_POST_ID IS NULL''',(status,pid,locked['offering_id']))
            if changed!=1:raise BusinessRuleError('Discussion changed. Reload.')
            from core.audit import log_activity
            log_activity(user.user_id,'DISCUSSION_MODERATED',f'Topic {pid}: {locked["post_status"]} -> {status}')
    return {'status': status}


def item_list(user, offering_id):
    offering_access(user, offering_id)
    return fetch_all(f'''SELECT ITEM_ID, OFFERING_ID, ITEM_KIND, TITLE, BODY, RESOURCE_PATH, UPDATED_AT
       FROM {table('EDU15_STUDY_ITEM')} WHERE OWNER_USER_ID=? AND OFFERING_ID=?
       ORDER BY UPDATED_AT DESC FETCH FIRST 200 ROWS ONLY''', (user.user_id, positive(offering_id)))


def clean_item(payload):
    kind = str(payload.get('item_kind') or '').upper()
    if kind not in ('NOTE','BOOKMARK'):
        raise ValidationError('item_kind must be NOTE or BOOKMARK.')
    title = content(payload.get('title'), 'title', 160)
    body = content(payload.get('body') or '', 'body', 4000, required=False)
    path = payload.get('resource_path') or ''
    if not isinstance(path, str) or len(path) > 500 or ('://' in path) or ('\\' in path) or ('//' in path) or ('#' in path):
        raise ValidationError('Only internal course paths are supported.')
    if path and (not path.startswith('/offerings/') or not path[11:].split('?',1)[0].isdigit()):
        raise ValidationError('Bookmarks must point to an internal offering.')
    return kind, title, body, path


def create_item(user, offering_id, payload):
    offering_access(user, offering_id)
    kind, title, body, path = clean_item(payload)
    if path and int(path[11:].split('?',1)[0]) != positive(offering_id):
        raise ValidationError('Bookmark path must belong to this class.')
    execute(f'''INSERT INTO {table('EDU15_STUDY_ITEM')}
      (OWNER_USER_ID, OFFERING_ID, ITEM_KIND, TITLE, BODY, RESOURCE_PATH)
      VALUES (?, ?, ?, ?, ?, ?)''', (user.user_id, positive(offering_id), kind, title, body, path))
    return {'created': True}


def delete_item(user, item_id):
    n = execute(f'''DELETE FROM {table('EDU15_STUDY_ITEM')}
       WHERE ITEM_ID=? AND OWNER_USER_ID=?''', (positive(item_id), user.user_id))
    if n < 1: raise NotFoundError('Study item not found.')
    return {'deleted': True}


def update_item(user, item_id, payload):
    row = fetch_one(f'''SELECT OFFERING_ID FROM {table('EDU15_STUDY_ITEM')}
       WHERE ITEM_ID=? AND OWNER_USER_ID=?''', (positive(item_id), user.user_id))
    if not row: raise NotFoundError('Study item not found.')
    offering_access(user, row['offering_id'])
    kind, title, body, path = clean_item(payload)
    if path and int(path[11:].split('?',1)[0]) != row['offering_id']:
        raise ValidationError('Bookmark path must belong to this class.')
    execute(f'''UPDATE {table('EDU15_STUDY_ITEM')}
      SET ITEM_KIND=?,TITLE=?,BODY=?,RESOURCE_PATH=?,UPDATED_AT=SYSTIMESTAMP
      WHERE ITEM_ID=? AND OWNER_USER_ID=?''', (kind,title,body,path,positive(item_id),user.user_id))
    return {'updated': True}


def assigned_practice(assignment_id, offering_id):
    a = fetch_one(f'''SELECT a.ASSIGNMENT_ID, a.ALLOW_RESUBMISSION,a.PRACTICE_MAX_MARKS,
     COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AS OFFERING_ID, a.COMPONENT_ID
     FROM {table('ASSIGNMENT')} a
     LEFT JOIN {table('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
     LEFT JOIN {table('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
     WHERE a.ASSIGNMENT_ID=?''', (positive(assignment_id),))
    if not a or a['offering_id'] != positive(offering_id) or a['component_id'] is not None:
        raise ValidationError('Group work is available for practice assignments in this class only.')
    return a


def team_access(user, team_id, write=False, staff=False):
    team_id = positive(team_id, 'team_id')
    team = fetch_one(f'''SELECT TEAM_ID,OFFERING_ID,ASSIGNMENT_ID,TEAM_NAME,TEAM_STATUS
      FROM {table('EDU15_TEAM')} t WHERE TEAM_ID=? AND EXISTS (SELECT 1 FROM {table('ASSIGNMENT')} a WHERE a.ASSIGNMENT_ID=t.ASSIGNMENT_ID AND a.COMPONENT_ID IS NULL)''', (team_id,))
    if not team: raise NotFoundError('Team not found.')
    offering_access(user, team['offering_id'], write=write, instructor=staff)
    if role(user)=='STUDENT':
        if not fetch_one(f'''SELECT 1 AS OK FROM {table('EDU15_TEAM_MEMBER')}
              WHERE TEAM_ID=? AND STUDENT_ID=?''',(team_id,user.student_id)):
            raise PermissionDeniedError('You are not a member of this team.')
    if write and team['team_status'] != 'OPEN':
        raise BusinessRuleError('This team is archived.')
    return team


def list_teams(user, offering_id):
    offering_access(user, offering_id)
    if role(user)=='STUDENT':
        return fetch_all(f'''SELECT t.TEAM_ID,t.OFFERING_ID,t.ASSIGNMENT_ID,t.TEAM_NAME,t.TEAM_STATUS
         FROM {table('EDU15_TEAM')} t JOIN {table('EDU15_TEAM_MEMBER')} m ON m.TEAM_ID=t.TEAM_ID
         WHERE t.OFFERING_ID=? AND m.STUDENT_ID=? AND EXISTS (SELECT 1 FROM {table('ASSIGNMENT')} a WHERE a.ASSIGNMENT_ID=t.ASSIGNMENT_ID AND a.COMPONENT_ID IS NULL) ORDER BY t.TEAM_NAME''',(positive(offering_id),user.student_id))
    return fetch_all(f'''SELECT TEAM_ID,OFFERING_ID,ASSIGNMENT_ID,TEAM_NAME,TEAM_STATUS
       FROM {table('EDU15_TEAM')} t WHERE OFFERING_ID=? AND EXISTS (SELECT 1 FROM {table('ASSIGNMENT')} a WHERE a.ASSIGNMENT_ID=t.ASSIGNMENT_ID AND a.COMPONENT_ID IS NULL) ORDER BY TEAM_NAME''',(positive(offering_id),))


def audit_event(team_id, user_id, kind, details=''):
    execute(f'''INSERT INTO {table('EDU15_TEAM_EVENT')} (TEAM_ID,ACTOR_USER_ID,EVENT_KIND,DETAILS)
       VALUES (?, ?, ?, ?)''', (team_id,user_id,kind,details[:500]))


def create_team(user, offering_id, payload):
    offering_access(user, offering_id, write=True, instructor=True)
    aid = positive(payload.get('assignment_id'), 'assignment_id')
    assigned_practice(aid, offering_id)
    name=content(payload.get('team_name'), 'team_name', 100)
    if fetch_one(f'''SELECT 1 AS OK FROM {table('EDU15_TEAM')}
        WHERE ASSIGNMENT_ID=? AND TEAM_NAME=?''', (aid,name)):
        raise BusinessRuleError('A team with this name already exists for this assignment.')
    with oracle_transaction():
        execute(f'''INSERT INTO {table('EDU15_TEAM')}
          (OFFERING_ID,ASSIGNMENT_ID,TEAM_NAME,CREATED_BY_USER_ID) VALUES (?,?,?,?)''',
          (positive(offering_id),aid,name,user.user_id))
        team=fetch_one(f'''SELECT TEAM_ID FROM {table('EDU15_TEAM')}
            WHERE OFFERING_ID=? AND ASSIGNMENT_ID=? AND TEAM_NAME=?''', (positive(offering_id),aid,name))
        audit_event(team['team_id'],user.user_id,'CREATE','Practice group created')
    return team


def team_detail(user, team_id):
    team=team_access(user,team_id)
    members=fetch_all(f'''SELECT m.STUDENT_ID,s.STUDENT_NAME,m.ADDED_AT FROM {table('EDU15_TEAM_MEMBER')} m
      JOIN {table('STUDENT')} s ON s.STUDENT_ID=m.STUDENT_ID
      WHERE m.TEAM_ID=? ORDER BY s.STUDENT_NAME''',(team['team_id'],))
    versions=fetch_all(f'''SELECT r.REVISION_ID,r.VERSION_NO,r.AUTHOR_USER_ID,u.USERNAME AS AUTHOR_NAME,
       r.PROJECT_TEXT,r.CREATED_AT,r.REVIEW_FEEDBACK,r.PRACTICE_MARKS,r.REVIEWED_AT FROM {table('EDU15_TEAM_REVISION')} r
       JOIN {table('LMS_USER')} u ON u.USER_ID=r.AUTHOR_USER_ID
       WHERE r.TEAM_ID=? ORDER BY r.VERSION_NO DESC FETCH FIRST 20 ROWS ONLY''',(team['team_id'],))
    events=fetch_all(f'''SELECT e.EVENT_ID,e.EVENT_KIND,e.DETAILS,e.CREATED_AT,u.USERNAME AS ACTOR
       FROM {table('EDU15_TEAM_EVENT')} e JOIN {table('LMS_USER')} u ON u.USER_ID=e.ACTOR_USER_ID
       WHERE e.TEAM_ID=? ORDER BY e.EVENT_ID DESC FETCH FIRST 30 ROWS ONLY''',(team['team_id'],))
    assignment=assigned_practice(team['assignment_id'],team['offering_id'])
    team['practice_max_marks']=assignment['practice_max_marks']
    return {'team':team,'members':members,'revisions':versions,'events':events}


def lock_open_team(user, team_id, staff=False):
    """Called inside a transaction after the initial authorization check."""
    locked = fetch_one(f'''SELECT TEAM_ID,TEAM_STATUS FROM {table('EDU15_TEAM')}
        WHERE TEAM_ID=? FOR UPDATE''', (team_id,))
    if not locked:
        raise NotFoundError('Team not found.')
    if locked['team_status'] != 'OPEN':
        raise BusinessRuleError('This team is archived.')
    return team_access(user, team_id, write=True, staff=staff)


def add_member(user, team_id, student_id):
    team=team_access(user,team_id,write=True,staff=True)
    student_id=positive(student_id,'student_id')
    if not fetch_one(f'''SELECT 1 AS OK FROM {table('ENROLLMENT')} WHERE OFFERING_ID=? AND STUDENT_ID=?
      AND ENROLLMENT_STATUS='ENROLLED' ''',(team['offering_id'],student_id)):
        raise ValidationError('Student must be enrolled in this class.')
    with oracle_transaction():
        lock_open_team(user, team['team_id'], staff=True)
        if fetch_one(f'''SELECT 1 AS OK FROM {table('EDU15_TEAM_REVISION')} WHERE TEAM_ID=? AND ROWNUM=1''',(team['team_id'],)):
            raise BusinessRuleError('Team membership is locked after the first revision.')
        duplicate = fetch_one(f'''SELECT 1 AS OK FROM {table('EDU15_TEAM_MEMBER')} m
            JOIN {table('EDU15_TEAM')} t ON t.TEAM_ID=m.TEAM_ID
            WHERE t.ASSIGNMENT_ID=? AND m.STUDENT_ID=? AND ROWNUM=1''',
            (team['assignment_id'],student_id))
        if duplicate:
            raise BusinessRuleError('Student already belongs to a team for this assignment.')
        execute(f'''INSERT INTO {table('EDU15_TEAM_MEMBER')} (TEAM_ID,ASSIGNMENT_ID,STUDENT_ID,ADDED_BY_USER_ID)
          VALUES (?,?,?,?)''', (team['team_id'],team['assignment_id'],student_id,user.user_id))
        audit_event(team['team_id'],user.user_id,'ADD_MEMBER',f'Student {student_id} joined')
    return {'added': True}


def remove_member(user, team_id, student_id):
    team=team_access(user,team_id,write=True,staff=True)
    with oracle_transaction():
        lock_open_team(user, team['team_id'], staff=True)
        if fetch_one(f'''SELECT 1 AS OK FROM {table('EDU15_TEAM_REVISION')} WHERE TEAM_ID=? AND ROWNUM=1''',(team['team_id'],)):
            raise BusinessRuleError('Team membership is locked after the first revision.')
        n=execute(f'''DELETE FROM {table('EDU15_TEAM_MEMBER')} WHERE TEAM_ID=? AND STUDENT_ID=?''',
          (team['team_id'],positive(student_id,'student_id')))
        if not n: raise NotFoundError('Membership not found.')
        audit_event(team['team_id'],user.user_id,'REMOVE_MEMBER',f'Student {student_id} removed')
    return {'removed': True}


def add_revision(user, team_id, project_text):
    team=team_access(user,team_id,write=True)
    if role(user)!='STUDENT':
        raise PermissionDeniedError('Only a team member can submit a collaborative revision.')
    work=content(project_text,'project_text',16000)
    a=assigned_practice(team['assignment_id'],team['offering_id'])
    with oracle_transaction():
        lock_open_team(user, team['team_id'])
        previous=fetch_one(f'''SELECT MAX(VERSION_NO) AS LAST_VERSION FROM {table('EDU15_TEAM_REVISION')}
          WHERE TEAM_ID=?''',(team['team_id'],))
        v=int(previous['last_version'] or 0)+1
        if v > 100:
            raise BusinessRuleError('Maximum 100 team revisions reached.')
        if v>1 and str(a['allow_resubmission']).upper()!='Y':
            raise BusinessRuleError('This assignment does not allow multiple revisions.')
        execute(f'''INSERT INTO {table('EDU15_TEAM_REVISION')}
          (TEAM_ID,VERSION_NO,AUTHOR_USER_ID,PROJECT_TEXT) VALUES (?,?,?,?)''',
          (team['team_id'],v,user.user_id,work))
        audit_event(team['team_id'],user.user_id,'REVISION',f'Practice revision {v}')
    return {'version':v,'practice_only':True,'official_grade_updated':False}


def review_revision(user, team_id, revision_id, feedback, marks=None):
    team=team_access(user,team_id,staff=True)
    feedback=content(feedback,'feedback',2000)
    if marks in (None, ''):
        mark_value=None
    else:
        maximum=assigned_practice(team['assignment_id'],team['offering_id'])['practice_max_marks']
        if maximum is None:
            raise ValidationError('This practice assignment does not have a marks maximum.')
        try:
            mark_value=Decimal(str(marks))
            max_value=Decimal(str(maximum))
        except (InvalidOperation,ValueError):
            raise ValidationError('Invalid practice score.')
        if not mark_value.is_finite() or mark_value < 0 or mark_value > max_value or mark_value.as_tuple().exponent < -2:
            raise ValidationError('Practice score must be between zero and the assignment maximum, to two decimal places.')
    with oracle_transaction():
        n=execute(f'''UPDATE {table('EDU15_TEAM_REVISION')}
          SET REVIEW_FEEDBACK=?,PRACTICE_MARKS=?,REVIEWED_BY_USER_ID=?,REVIEWED_AT=SYSTIMESTAMP
          WHERE TEAM_ID=? AND REVISION_ID=?''', (feedback,mark_value,user.user_id,team['team_id'],positive(revision_id,'revision_id')))
        if n<1: raise NotFoundError('Revision not found.')
        audit_event(team['team_id'],user.user_id,'REVIEW',f'Review for revision {revision_id}')
    return {'reviewed':True,'practice_marks':str(mark_value) if mark_value is not None else None,'official_grade_updated':False}


def archive_team(user, team_id):
    team=team_access(user,team_id,staff=True)
    with oracle_transaction():
        execute(f'''UPDATE {table('EDU15_TEAM')} SET TEAM_STATUS='ARCHIVED' WHERE TEAM_ID=?''',(team['team_id'],))
        audit_event(team['team_id'],user.user_id,'ARCHIVE','Practice group archived')
    return {'archived':True}
