"""Bounded, opt-in local health endpoint benchmark. No authenticated or write requests."""
import argparse,json,sys,time,urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from math import ceil

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def probe(port,version):
    start=time.perf_counter();status='failed'
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(f'http://127.0.0.1:{port}/api/health/',timeout=5) as response:
            raw=response.read(8193)
            if len(raw)<=8192:
                data=json.loads(raw)
                if response.status==200 and data.get('status')=='ok' and data.get('service')=='edusphere-django-backend' and data.get('version')==version:status='ok'
    except Exception:pass
    return status,(time.perf_counter()-start)*1000


def benchmark(port,version,total,workers,call=probe):
    if not (type(port) is int and 1024<=port<=65535 and type(total) is int and 1<=total<=200 and type(workers) is int and 1<=workers<=8 and workers<=total):raise ValueError('Invalid bounded configuration.')
    if call(port,version)[0]!='ok':return {'status':'CONTROL_FAILED','requests':0}
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:rows=list(pool.map(lambda _:call(port,version),range(total)))
    elapsed=time.perf_counter()-start;times=sorted(t for _,t in rows);ok=sum(s=='ok' for s,_ in rows)
    return {'status':'PASS_HEALTH_ONLY' if ok==total else 'REVIEW','requests':total,'success':ok,'failed':total-ok,'workers':workers,'elapsed_seconds':round(elapsed,4),'requests_per_second':round(total/max(elapsed,0.000001),2),'p50_ms':round(times[ceil(total*.5)-1],2),'p95_ms':round(times[ceil(total*.95)-1],2),'max_ms':round(times[-1],2),'note':'Public health endpoint only; not database or LMS load acceptance.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8002);p.add_argument('--version',required=True);p.add_argument('--requests',type=int,default=100);p.add_argument('--workers',type=int,default=4);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-local-staging',action='store_true');a=p.parse_args()
    if not a.confirm_local_staging or a.report.exists():p.error('Explicit staging confirmation and fresh report required.')
    try:r=benchmark(a.port,a.version,a.requests,a.workers)
    except ValueError as e:p.error(str(e))
    with a.report.open('x',encoding='utf8') as f:json.dump(r,f,indent=2)
    print(r['status']);return int(r['status']!='PASS_HEALTH_ONLY')
if __name__=='__main__':sys.exit(main())
