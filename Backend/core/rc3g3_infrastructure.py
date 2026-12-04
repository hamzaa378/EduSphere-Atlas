"""Non-secret Redis deployment diagnostics. Native probe never mutates Redis."""
from urllib.parse import urlsplit


def redis_configuration(url):
    if not url:return {'state':'disabled'}
    try:
        p=urlsplit(url)
        if p.scheme not in ('redis','rediss') or not p.hostname or p.fragment:raise ValueError()
        port=p.port
        # Redis URL query options can override certificate verification; do not bless them.
        if p.query:raise ValueError()
        loopback=p.hostname in ('localhost','127.0.0.1','::1')
        auth=bool(p.password)
        secure=p.scheme=='rediss'
        return {'state':'configured' if (loopback or secure) and auth else 'review','tls':secure,'loopback':loopback,'credential_configured':auth}
    except (ValueError,TypeError,AttributeError):return {'state':'review'}


def redis_probe(client):
    """PING and INFO only; verify persistence and eviction metadata when ACL permits."""
    try:
        if client.ping() is not True:return {'status':'unavailable'}
    except Exception:return {'status':'unavailable'}
    try:
        memory=client.info('memory'); persistence=client.info('persistence'); replication=client.info('replication')
        noeviction=memory.get('maxmemory_policy')=='noeviction'
        aof=persistence.get('aof_enabled')==1 and persistence.get('aof_last_write_status')=='ok'
        primary=replication.get('role')=='master'
        return {'status':'review' if not (noeviction and aof and primary) else 'metadata_match','ping':True,'noeviction':noeviction,'aof_healthy':aof,'primary':primary,'note':'Metadata only; replay durability across crash/failover is not verified.'}
    except Exception:return {'status':'metadata_unavailable','ping':True}
