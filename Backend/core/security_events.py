"""Bounded, credential-free security event reporting to the operator log."""
import logging
from collections import Counter
from threading import Lock
from time import monotonic

logger=logging.getLogger('edusphere.security')
EVENTS=frozenset({'auth_rejected','auth_limited','shared_auth_unavailable','mfa_rejected','refresh_rejected','session_revoked','password_changed','authorization_denied','upload_rejected'})
_lock=Lock();_counts=Counter();_totals=Counter();_last=0.0


def security_event(event):
    if event not in EVENTS:return
    # Coalesce noisy events. Never include usernames, tokens, IPs, paths or payloads.
    global _last
    try:
        from core.local_state import configured, record_event
        if configured():record_event(event)
    except Exception:
        # Authentication denial must not turn into a successful request or fail due to logging.
        logger.error('Durable security counter unavailable')
    with _lock:
        _counts[event]+=1;_totals[event]+=1
        now=monotonic()
        if now-_last>=30:
            snapshot=dict(_counts);_counts.clear();_last=now
            logger.warning('Security event counts: %s',snapshot)


def security_summary():
    with _lock: result={'scope':'current backend process since startup','counts':{event:_totals[event] for event in sorted(EVENTS)},'note':'Operational counters are not verified security incidents; no account or request data.'}
    try:
        from core.local_state import configured,event_history,hourly_history
        result['durable_status']='available' if configured() else 'disabled'
        if configured():
            result['daily_history']=event_history()
            result['hourly_history']=hourly_history()
    except Exception:result['durable_status']='unavailable'
    try:
        from core.local_state import configured
        from core.rc3g3_incidents import stored_summary
        result['security_review']=stored_summary() if configured() else {'status':'disabled'}
    except Exception:result['security_review']={'status':'unavailable'}
    from core.security_readiness import report
    result['readiness']=report()
    from core.operational_metrics import metrics
    result['operational_metrics']=metrics.snapshot()
    from database.connection import connection_statistics
    result['oracle_connection_counters']=connection_statistics()
    return result
