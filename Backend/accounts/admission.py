"""Atomic, bounded process-local admission for public authentication routes.

Not a distributed rate limiter. Never trust forwarded addresses; deployments
with multiple processes require a shared gateway limiter as well.
"""
from collections import deque
from threading import Lock
from time import monotonic
from ipaddress import ip_address
from hashlib import sha256
from rest_framework.throttling import BaseThrottle
from .shared_security import shared_allow
from core.security_events import security_event
from core.production_ingress import trusted_client


class Admission:
    def __init__(self,clock=monotonic,max_keys=10000):
        self.clock=clock;self.max_keys=max_keys;self.lock=Lock();self.events={}
    def allow(self,rules):
        with self.lock:
            now=self.clock()
            # Each key has a fixed window. Remove expired keys before admitting
            # a new identity; never evict a live limiter entry to make room.
            for key,(window,events) in list(self.events.items()):
                while events and events[0]<=now-window:events.popleft()
                if not events:del self.events[key]
            if len(self.events)+sum(key not in self.events for key,_,_ in rules)>self.max_keys:return False
            for key,limit,window in rules:
                old=self.events.get(key)
                if old is not None and len(old[1])>=limit:return False
            for key,limit,window in rules:
                self.events.setdefault(key,(window,deque()))[1].append(now)
            return True


admission=Admission()


def address(request):
    try:
        value=ip_address(trusted_client(request) or request.META.get('REMOTE_ADDR',''))
        return str(value.ipv4_mapped or value) if value.version==6 else str(value)
    except ValueError:return 'unknown'


class PublicAuthThrottle(BaseThrottle):
    scope='login';ip_limit=10;window=60;global_limit=600
    def allow_request(self,request,view):
        prefix=self.scope
        rules=[((prefix,'global'),self.global_limit,self.window),((prefix,'ip',address(request)),self.ip_limit,self.window)]
        if prefix=='login':
            payload=request.data
            name=payload.get('username') if isinstance(payload,dict) else None
            if isinstance(name,str) and len(name)<=50:
                digest=sha256(name.strip().casefold().encode('utf-8',errors='replace')).hexdigest()
                rules.append(((prefix,'identity',digest),10,60))
        decision=shared_allow(rules)
        allowed=admission.allow(rules) if decision is None else decision
        if not allowed:security_event('auth_limited')
        return allowed
    def wait(self):return self.window
