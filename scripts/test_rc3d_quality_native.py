"""Read-only loopback staging API acceptance for the RC3-D quality reports.
Provide a mapped course, a fixed-form quiz, and a valid CSV cell in that course.
No official academic changes; the POST endpoint is a read-only comparison.
"""
import argparse,json,sys
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener,HTTPRedirectHandler,ProxyHandler,Request
from urllib.error import HTTPError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',default='http://127.0.0.1:8002/api');p.add_argument('--offering-id',type=int,required=True);p.add_argument('--quiz-id',type=int,required=True);p.add_argument('--enrollment-id',type=int,required=True);p.add_argument('--component-id',type=int,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-staging',action='store_true');a=p.parse_args();base=urlsplit(a.base)
    if not a.confirm_staging or base.scheme not in ('http','https') or base.hostname not in ('localhost','127.0.0.1','::1') or base.username or base.password or base.query or base.fragment or base.path.rstrip('/')!='/api' or a.report.exists() or not all(0<x<=2147483647 for x in (a.offering_id,a.quiz_id,a.enrollment_id,a.component_id)):p.error('Explicit staging confirmation, valid IDs, loopback /api and fresh report required.')
    tokens={r:getpass(f'{r} staging access token: ') for r in ('authorized instructor','unrelated instructor','student')}
    if any(not t or len(t)>8192 or any(c.isspace() for c in t) for t in tokens.values()):p.error('Invalid access token.')
    opener=build_opener(ProxyHandler({}),NoRedirect());root=a.base.rstrip('/');prefix=f'/academic-suite/offerings/{a.offering_id}'
    payload={'csv':f'enrollment_id,component_id,marks_obtained\n{a.enrollment_id},{a.component_id},0'}
    endpoints=[('published_quality',prefix+'/published-quality/',None),('grade_comparison',prefix+'/grade-comparison/',payload),('item_quality',f'/quizzes/{a.quiz_id}/item-quality/',None)]
    results={'status':'FAIL','checks':{},'academic_writes':False}
    for role,token in tokens.items():
        for name,path,body in endpoints:
            key=f'{role}:{name}';expected=200 if role=='authorized instructor' else 403
            try:
                req=Request(root+path,data=json.dumps(body).encode() if body else None,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method='POST' if body else 'GET')
                with opener.open(req,timeout=30) as response:
                    raw=response.read(1024*1024+1);data=json.loads(raw)['data'];ok=(response.status==expected and len(raw)<=1024*1024 and 'no-store' in response.headers.get('Cache-Control',''))
                    if name=='published_quality':ok=ok and data['read_only'] is True and 'student_id' not in raw.decode() and 'enrollment_id' not in raw.decode()
                    elif name=='grade_comparison':ok=ok and data['read_only'] is True and len(data['rows'])==1
                    else:ok=ok and 'items' in data and 'student_id' not in raw.decode()
            except HTTPError as e:ok=e.code==expected and expected==403;e.close()
            except Exception:ok=False
            results['checks'][key]=bool(ok)
    if all(results['checks'].values()):results['status']='PASS'
    with a.report.open('x',encoding='utf8') as fp:json.dump(results,fp,indent=2)
    print(results['status']+': RC3-D read-only staging acceptance');return int(results['status']!='PASS')

if __name__=='__main__':sys.exit(main())
