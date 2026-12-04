"""Private saved discussion list, not delivery of email or push notifications."""
import time
from django.conf import settings
from core import local_state
from core.exceptions import PermissionDeniedError,ValidationError,NotFoundError,BusinessRuleError
from database.query import fetch_one,fetch_all
from database.schema import object_name as t
from .services import offering_access
from .rc3e_peer import ident

MAX_USER=100
MAX_GLOBAL=20000
RETENTION=180*86400

def enabled():return bool(getattr(settings,'RC3E_TOPIC_FOLLOWS_ENABLED',False) and local_state.configured())

def authorize(user,oid):
    if user.role not in ('STUDENT','INSTRUCTOR'):raise PermissionDeniedError('Course participant required.')
    oid=ident(oid);offering_access(user,oid);return oid

def initialize(db):
    db.execute('CREATE TABLE IF NOT EXISTS topic_follow_v1 (uid INTEGER NOT NULL,oid INTEGER NOT NULL,topic INTEGER NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(uid,oid,topic))')

def list_follows(user,oid):
    oid=authorize(user,oid)
    if not enabled():return {'enabled':False,'items':[]}
    with local_state.connection() as db:
        initialize(db)
        ids=[r[0] for r in db.execute('SELECT topic FROM topic_follow_v1 WHERE uid=? AND oid=? AND updated>=? ORDER BY topic DESC LIMIT 100',(user.user_id,oid,int(time.time())-RETENTION))]
    if not ids:return {'enabled':True,'items':[]}
    rows=fetch_all(f'''SELECT p.POST_ID,p.TITLE,p.POST_STATUS,
          (SELECT COUNT(*) FROM {t('EDU15_POST')} r WHERE r.OFFERING_ID=p.OFFERING_ID AND r.PARENT_POST_ID=p.POST_ID) AS REPLY_COUNT
          FROM {t('EDU15_POST')} p WHERE p.OFFERING_ID=? AND p.PARENT_POST_ID IS NULL AND p.POST_ID IN ({','.join('?' for _ in ids)}) ORDER BY p.POST_ID DESC''',(oid,*ids))
    authorize(user,oid)
    return {'enabled':True,'items':[{'post_id':r['post_id'],'title':r['title'],'post_status':r['post_status'],'reply_count':r['reply_count']} for r in rows if int(r['post_id']) in ids]}

def change(user,oid,topic,payload):
    oid=authorize(user,oid);topic=ident(topic)
    if not enabled():raise BusinessRuleError('Saved discussions are disabled.')
    if not isinstance(payload,dict) or set(payload)!={'following'} or type(payload['following']) is not bool:raise ValidationError('Explicit follow status required.')
    following=payload['following'];now=int(time.time())
    if following and not fetch_one(f'SELECT POST_ID FROM {t("EDU15_POST")} WHERE OFFERING_ID=? AND POST_ID=? AND PARENT_POST_ID IS NULL',(oid,topic)):raise NotFoundError('Discussion not found.')
    with local_state.connection() as db:
        initialize(db);db.execute('BEGIN IMMEDIATE');db.execute('DELETE FROM topic_follow_v1 WHERE updated<?',(now-RETENTION,))
        authorize(user,oid)
        if following:
            exists=db.execute('SELECT 1 FROM topic_follow_v1 WHERE uid=? AND oid=? AND topic=?',(user.user_id,oid,topic)).fetchone()
            if not exists and (db.execute('SELECT COUNT(*) FROM topic_follow_v1 WHERE uid=?',(user.user_id,)).fetchone()[0]>=MAX_USER or db.execute('SELECT COUNT(*) FROM topic_follow_v1').fetchone()[0]>=MAX_GLOBAL):raise BusinessRuleError('Saved discussion capacity reached.')
            db.execute('INSERT INTO topic_follow_v1 VALUES(?,?,?,?) ON CONFLICT(uid,oid,topic) DO UPDATE SET updated=excluded.updated',(user.user_id,oid,topic,now))
        else:db.execute('DELETE FROM topic_follow_v1 WHERE uid=? AND oid=? AND topic=?',(user.user_id,oid,topic))
    return {'post_id':topic,'following':following}
