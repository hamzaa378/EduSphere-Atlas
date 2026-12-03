"""Optional shared authentication admission and provisioned administrator TOTP.
Secrets are operator-provisioned, never returned to clients or logged.
A configured shared service failing is a denial, not a local fallback.
"""
import base64
import binascii
import hashlib
import hmac
import json
import re
import struct
import time
import uuid
from django.conf import settings
from core.judge_capacity import _client
from core.security_events import security_event

# One atomic admission across all applicable buckets. All keys share a hash tag.
# Global limits bound the number of live identity keys created by successful requests.
AUTH_SCRIPT = '''local t=redis.call('TIME'); local now=t[1]*1000+math.floor(t[2]/1000)
for i,k in ipairs(KEYS) do
 local w=tonumber(ARGV[2*i-1]); local lim=tonumber(ARGV[2*i]);
 redis.call('ZREMRANGEBYSCORE',k,'-inf',now-w)
 if redis.call('ZCARD',k)>=lim then return 0 end
end
for i,k in ipairs(KEYS) do
 local w=tonumber(ARGV[2*i-1]); redis.call('ZADD',k,now,ARGV[#ARGV]);redis.call('PEXPIRE',k,w+1000)
end
return 1'''
# Keep a high-water counter for each secret version, not only a used-code set.
# No expiry is needed: one key per provisioned administrator and secret version.
MFA_SCRIPT = '''local previous=redis.call('GET',KEYS[1]); local counter=tonumber(ARGV[1]);
if previous and tonumber(previous)>=counter then return 0 end
redis.call('SET',KEYS[1],ARGV[1]); return 1'''


def namespace():
    value=getattr(settings,'AUTH_REDIS_NAMESPACE','edusphere-auth')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',value): raise ValueError('Invalid auth namespace.')
    return '{'+value+'}'


def shared_allow(rules):
    url=getattr(settings,'AUTH_REDIS_URL','')
    if not url:return None
    try:
        keys=[namespace()+':rate:'+hashlib.sha256(json.dumps(key,separators=(',',':')).encode()).hexdigest() for key,_,_ in rules]
        args=[v for _,limit,window in rules for v in (int(window*1000),limit)]
        client=_client(url)
        try:return client.eval(AUTH_SCRIPT,len(keys),*keys,*args,uuid.uuid4().hex)==1
        finally:client.close()
    except Exception:
        security_event('shared_auth_unavailable')
        return False


def mfa_required(user):
    return getattr(settings,'ADMIN_MFA_REQUIRED',False) and user.get('role')=='ADMIN'


def _secret(user):
    raw=getattr(settings,'ADMIN_MFA_SECRETS',{}).get(str(int(user['user_id'])))
    if not isinstance(raw,str) or not re.fullmatch(r'[A-Z2-7]{32,128}',raw):raise ValueError('MFA not provisioned.')
    try: key=base64.b32decode(raw+'='*((-len(raw))%8),casefold=False)
    except (ValueError,binascii.Error):raise ValueError('MFA not provisioned.') from None
    if len(key)<20:raise ValueError('MFA secret too short.')
    return key


def _version(user,key):
    # Secret rotation invalidates prior MFA claims without revealing the seed.
    return hmac.new(settings.JWT_SECRET.encode(),b'admin-mfa-v1:'+str(user['user_id']).encode()+b':'+key,hashlib.sha256).hexdigest()


def totp(key,counter):
    digest=hmac.new(key,struct.pack('>Q',counter),hashlib.sha1).digest()
    offset=digest[-1]&15
    return f'{(int.from_bytes(digest[offset:offset+4],"big")&0x7fffffff)%1000000:06d}'


def verify_mfa(user,code,now=None):
    """Return signed-claim marker only after a fresh single-use code succeeds."""
    if not mfa_required(user):return None
    try:
        if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code):raise ValueError()
        key=_secret(user);version=_version(user,key)
        url=getattr(settings,'AUTH_REDIS_URL','')
        if not url:raise ValueError()
        counter=int((time.time() if now is None else now)//30)
        matches=[n for n in (counter-1,counter,counter+1) if n>=0 and hmac.compare_digest(totp(key,n),code)]
        if not matches:raise ValueError()
        client=_client(url)
        try: accepted=client.eval(MFA_SCRIPT,1,namespace()+':mfa:'+version,max(matches))==1
        finally:client.close()
        if not accepted:raise ValueError()
        return version
    except Exception:raise ValueError('Administrator verification failed.') from None


def mfa_claim_valid(user,claims):
    if not mfa_required(user):return True
    try:
        marker=claims.get('mfa')
        return isinstance(marker,str) and hmac.compare_digest(marker,_version(user,_secret(user)))
    except (ValueError,TypeError,KeyError):return False
