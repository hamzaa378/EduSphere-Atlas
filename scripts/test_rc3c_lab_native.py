"""Loopback disposable-staging queue acceptance. Uses only fixed scratch code.
The backend and worker must share an isolated private queue file and the
staging Oracle configuration. No official academic records are written.
"""
import argparse
from getpass import getpass
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
from uuid import uuid4


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',default='http://127.0.0.1:8002/api')
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--confirm-isolated-staging',action='store_true')
    args=parser.parse_args()
    base=urlsplit(args.base)
    if (not args.confirm_isolated_staging or base.scheme not in ('http','https') or base.hostname not in ('127.0.0.1','localhost','::1') or base.username or base.password or base.query or base.fragment or base.path.rstrip('/')!='/api' or args.report.exists()):
        parser.error('Isolated loopback staging, /api base and new report required.')
    token=getpass('Staging student or instructor access token: ')
    if not token or len(token)>8192:parser.error('Invalid token.')
    opener=build_opener(ProxyHandler({}),NoRedirect())
    endpoint=args.base.rstrip('/')+'/quizzes/studio/jobs/'
    def request(method,suffix='',data=None):
        raw=json.dumps(data).encode() if data is not None else None
        req=Request(endpoint+suffix,data=raw,method=method,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        with opener.open(req,timeout=30) as response:
            if 'no-store' not in response.headers.get('Cache-Control',''):raise RuntimeError('Cache policy')
            return json.loads(response.read(256000))['data']
    report={'status':'FAIL','checks':{},'academic_writes':False}
    def require(name,value):
        report['checks'][name]=bool(value)
        if not value:raise RuntimeError(name)
    try:
        start=request('GET');require('enabled_empty_session',start['enabled'] and not start['items'])
        payload={'request_id':str(uuid4()),'language':'python','code':'print("RC3C_PRACTICE_FIXED")','input':''}
        first=request('POST',data=payload);require('queued',first['state']=='QUEUED')
        second=request('POST',data=payload);require('same_request_same_job',first['id']==second['id'])
        root=Path(__file__).resolve().parents[1]
        proc=subprocess.run([sys.executable,str(root/'Backend/manage.py'),'run_lab_queue','--confirm-practice-worker','--max-jobs','1'],cwd=root/'Backend',stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=220,check=False)
        require('worker_exit',proc.returncode==0)
        done=request('GET',first['id']+'/');require('fixed_output',done['state']=='COMPLETED' and done['result']['status']=='success' and done['result']['stdout'].strip()=='RC3C_PRACTICE_FIXED')
        cancelled=request('POST',data={**payload,'request_id':str(uuid4())});require('cancelled',request('DELETE',cancelled['id']+'/')['state']=='CANCELLED')
        report['status']='PASS'
    except Exception:
        # Do not print bearer tokens, raw response bodies, local paths or source.
        report['status']='FAIL'
    with args.report.open('x',encoding='utf-8') as fp:json.dump(report,fp,indent=2)
    print(report['status']+': RC3-C fixed practice queue acceptance')
    return int(report['status']!='PASS')


if __name__=='__main__':sys.exit(main())
