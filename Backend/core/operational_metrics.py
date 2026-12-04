"""Bounded process-local metrics. Never store request paths, IDs or payloads."""
from collections import Counter
from threading import Lock
from time import monotonic

BUCKETS_MS=(10,50,100,250,500,1000,5000)
METHODS=frozenset(('GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS'))

class Metrics:
    def __init__(self):
        self.lock=Lock(); self.counts=Counter(); self.latency=Counter(); self.active=0; self.peak=0
    def start(self):
        with self.lock:
            self.active+=1; self.peak=max(self.peak,self.active)
    def finish(self,method,status,seconds):
        method=method if method in METHODS else 'OTHER'
        family=f'{status//100}xx' if isinstance(status,int) and 100<=status<=599 else 'other'
        ms=max(0,seconds*1000)
        bucket=next((str(x) for x in BUCKETS_MS if ms<=x),'overflow')
        with self.lock:
            self.active-=1; self.counts[(method,family)]+=1; self.latency[bucket]+=1
    def snapshot(self):
        with self.lock:
            return {'scope':'current backend process','requests_completed':sum(self.counts.values()),'in_flight':self.active,'peak_in_flight':self.peak,'responses':[{'method':m,'status_family':s,'count':n} for (m,s),n in sorted(self.counts.items())],'latency_ms':{k:self.latency[k] for k in [*map(str,BUCKETS_MS),'overflow']},'note':'Non-streaming response creation time; not end-to-end client latency.'}

metrics=Metrics()

class OperationalMetricsMiddleware:
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        if not request.path_info.startswith('/api/'): return self.get_response(request)
        start=monotonic(); metrics.start(); status=500
        try:
            response=self.get_response(request); status=response.status_code; return response
        finally: metrics.finish(request.method,status,monotonic()-start)
