"""Read-only staging role/object boundary smoke test. Tokens are prompted, never logged."""
import argparse,getpass,json,sys,urllib.request,urllib.error
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--owned-offering',type=int,required=True);p.add_argument('--other-offering',type=int,required=True);p.add_argument('--other-student-assignment',type=int,required=True);p.add_argument('--other-student-submission',type=int,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-staging-read',action='store_true');a=p.parse_args()
    if not a.confirm_staging_read or a.report.exists() or a.owned_offering==a.other_offering or not all(0<x<=2147483647 for x in (a.owned_offering,a.other_offering,a.other_student_assignment,a.other_student_submission)):p.error('Explicit staging confirmation, different offerings, valid IDs and fresh report required.')
    tokens={r:getpass.getpass(r+' staging access token: ') for r in ('STUDENT','INSTRUCTOR','ADMIN')}
    base='http://127.0.0.1:8002/api/';rows=[]
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def read(role,path):
        req=urllib.request.Request(base+path,headers={'Authorization':'Bearer '+tokens[role]} if role else {})
        try:
            with opener.open(req,timeout=15) as r:return r.status,r.read(65536)
        except urllib.error.HTTPError as e:return e.code,b''
        except Exception:return 0,b''
    def record(label,role,path,expected):
        status,_=read(role,path);rows.append({'check':label,'status':status,'pass_':status in expected})
    for role in tokens:
        status,body=read(role,'auth/me/')
        try:actual=json.loads(body).get('role')
        except Exception:actual=None
        rows.append({'check':role+'_identity','status':status,'pass_':status==200 and actual==role})
    if all(r['pass_'] for r in rows):
        own=f'academic-suite/offerings/{a.owned_offering}/reconciliation/';other=f'academic-suite/offerings/{a.other_offering}/reconciliation/'
        record('anonymous_staff_report',None,own,(401,403));record('student_staff_report','STUDENT',own,(403,));record('instructor_own_report','INSTRUCTOR',own,(200,));record('instructor_other_report','INSTRUCTOR',other,(403,404));record('admin_report','ADMIN',own,(200,))
        record('student_foreign_attachment','STUDENT',f'assignments/{a.other_student_assignment}/submissions/{a.other_student_submission}/content/',(403,404))
        for role in ('STUDENT','INSTRUCTOR'):record(role+'_security_summary_denied',role,'auth/security-summary/',(403,))
        record('admin_security_summary','ADMIN','auth/security-summary/',(200,))
    passed=len(rows)==12 and all(r['pass_'] for r in rows)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'REVIEW','checks':rows,'note':'Selected read-only scope tests; operator must verify fixture ownership. No academic writes performed.'},indent=2),encoding='utf-8');return int(not passed)
if __name__=='__main__':sys.exit(main())
