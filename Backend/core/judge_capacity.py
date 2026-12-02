"""Optional shared Redis execution admission. One namespace per deployment.
Redis server time is authoritative; atomic scripts prevent worker-local races.
A failed or interrupted dispatch retains its lease until expiry (fail closed).
"""
from contextlib import contextmanager
import uuid
import re

class CapacityUnavailable(RuntimeError):
    pass

# Atomic sliding-window admission. No client-supplied keys or timing values.
RATE_SCRIPT = '''local t=redis.call('TIME'); local n=t[1]*1000+math.floor(t[2]/1000)
local k=KEYS[1]; local w=tonumber(ARGV[1]); local lim=tonumber(ARGV[2]);
redis.call('ZREMRANGEBYSCORE',k,'-inf',n-w)
if redis.call('ZCARD',k)>=lim then return 0 end
redis.call('ZADD',k,n,ARGV[3]); redis.call('PEXPIRE',k,w+1000); return 1'''
LEASE_SCRIPT = '''local t=redis.call('TIME'); local n=t[1]*1000+math.floor(t[2]/1000)
local k=KEYS[1]; local ttl=tonumber(ARGV[1]); local lim=tonumber(ARGV[2]);
redis.call('ZREMRANGEBYSCORE',k,'-inf',n)
if redis.call('ZCARD',k)>=lim then return 0 end
redis.call('ZADD',k,n+ttl,ARGV[3]); redis.call('PEXPIRE',k,300000); return 1'''


def _client(url):
    # Optional dependency; an explicitly configured limiter must never fall back.
    import redis
    return redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2,
                                retry_on_timeout=False)


def _configured():
    from django.conf import settings
    return getattr(settings,'QUIZ_JUDGE_REDIS_URL',''), settings


def _namespace(settings):
    value=getattr(settings,'QUIZ_JUDGE_REDIS_NAMESPACE','edusphere:judge')
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9:_-]{1,100}',value):
        raise CapacityUnavailable('Invalid shared judge namespace.')
    return value


def shared_rate(scope, user_id, limit, window):
    url,settings = _configured()
    if not url: return None
    if scope not in ('judge_exec','judge_preflight') or type(user_id) is not int or user_id<=0:
        raise CapacityUnavailable('Invalid judge principal.')
    try:
        client=_client(url)
        try: return bool(client.eval(RATE_SCRIPT,1,f'{_namespace(settings)}:rate:{scope}:{user_id}',int(window*1000),limit,uuid.uuid4().hex))
        finally: client.close()
    except Exception as exc: raise CapacityUnavailable('Shared judge admission unavailable.') from exc


@contextmanager
def sandbox_slot(timeout):
    url,settings=_configured()
    if not url:
        yield
        return
    key=_namespace(settings)+':active'; token=uuid.uuid4().hex
    try:
        limit=getattr(settings,'QUIZ_JUDGE_GLOBAL_CONCURRENCY',4)
        if type(limit) is not int or not 1<=limit<=64 or not 0<timeout<=240:
            raise ValueError('Invalid concurrency configuration.')
        client=_client(url)
        try: admitted=client.eval(LEASE_SCRIPT,1,key,int((timeout+30)*1000),limit,token)
        finally: client.close()
    except Exception as exc: raise CapacityUnavailable('Shared judge admission unavailable.') from exc
    if admitted != 1: raise CapacityUnavailable('Judge capacity is busy; retry later.')
    # Only release a successfully completed dispatch. A failed dispatch can
    # have uncertain cleanup; TTL bounds the conservative reservation.
    yield
    try:
        client=_client(url)
        try: client.zrem(key,token)
        finally: client.close()
    except Exception as exc: raise CapacityUnavailable('Shared judge admission unavailable.') from exc
