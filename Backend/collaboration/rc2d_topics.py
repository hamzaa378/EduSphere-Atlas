"""Explicit private topic acknowledgement; optional supplemental single-host store."""
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError
from database.query import fetch_one,fetch_all
from database.schema import object_name as t
from core import local_state
from .services import offering_access,positive


def annotate(user,oid,rows):
    if not local_state.configured() or not rows:return
    ids=[int(r['post_id']) for r in rows]
    try:
        marks=local_state.read_markers(int(user.user_id),int(oid),ids)
        current=fetch_all(f'''SELECT p.POST_ID,COALESCE(MAX(r.POST_ID),p.POST_ID) AS LAST_POST_ID
         FROM {t('EDU15_POST')} p LEFT JOIN {t('EDU15_POST')} r ON r.PARENT_POST_ID=p.POST_ID AND r.OFFERING_ID=p.OFFERING_ID
         WHERE p.OFFERING_ID=? AND p.PARENT_POST_ID IS NULL AND p.POST_ID IN ({','.join('?' for _ in ids)}) GROUP BY p.POST_ID''',(int(oid),*ids))
        latest={int(r['post_id']):int(r['last_post_id']) for r in current}
        for row in rows:
            key=int(row['post_id']);row['read_status']=('read' if marks.get(key,0)>=latest[key] else 'unread') if key in latest else 'unknown'
    except Exception:
        for row in rows:row['read_status']='unknown'


def acknowledge(user,oid,topic):
    offering_access(user,oid)
    oid,topic=positive(oid),positive(topic)
    if not local_state.configured():raise BusinessRuleError('Persistent discussion markers are disabled.')
    row=fetch_one(f'''SELECT p.POST_ID,COALESCE(MAX(r.POST_ID),p.POST_ID) AS LAST_POST_ID FROM {t('EDU15_POST')} p
      LEFT JOIN {t('EDU15_POST')} r ON r.PARENT_POST_ID=p.POST_ID AND r.OFFERING_ID=p.OFFERING_ID
      WHERE p.OFFERING_ID=? AND p.POST_ID=? AND p.PARENT_POST_ID IS NULL GROUP BY p.POST_ID''',(oid,topic))
    if not row:raise NotFoundError('Topic not found in selected course.')
    try:local_state.save_read(int(user.user_id),oid,topic,int(row['last_post_id']))
    except Exception:raise BusinessRuleError('Persistent discussion markers unavailable.') from None
    return {'read_status':'read','post_id':topic}
