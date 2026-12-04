"""Explicitly authorized localhost staging READ audit. No writes; no secrets in reports.
Use only synthetic accounts and submissions. See docs/RC3G1_AUTHORIZATION.md.
"""
import argparse
import getpass
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROLES={'student_a':'STUDENT','student_b':'STUDENT','teacher_a':'INSTRUCTOR','teacher_b':'INSTRUCTOR','admin':'ADMIN'}
KEYS=set(ROLES)|{'offering_a','offering_b','assignment_a','assignment_b','submission_a','submission_b','material_a','material_b'}


def validate_fixture(f):
    if not isinstance(f,dict) or set(f)!=KEYS or any(type(v) is not int or not 0<v<=2147483647 for v in f.values()):
        raise ValueError('Exact fixture keys and positive integer IDs required.')
    if len({f[r] for r in ROLES})!=5 or any(f[x+'_a']==f[x+'_b'] for x in ('offering','assignment','submission','material')):
        raise ValueError('Account and paired resource IDs must be distinct.')
    return f


def cases(f):
    a,b=f['offering_a'],f['offering_b']
    sa=f"assignments/{f['assignment_a']}/submissions/{f['submission_a']}/content/"
    sb=f"assignments/{f['assignment_b']}/submissions/{f['submission_b']}/content/"
    ma,mb=(f"materials/{f['material_'+x]}/" for x in ('a','b'))
    denial=(403,404)
    rows=[]
    def pair(name,role,own,other):
        rows.extend([(name+'_own',role,own,(200,)),(name+'_foreign',role,other,denial)])
    pair('student_a_submission','student_a',sa,sb);pair('student_b_submission','student_b',sb,sa)
    pair('teacher_a_submission','teacher_a',sa,sb);pair('teacher_b_submission','teacher_b',sb,sa)
    pair('student_a_material','student_a',ma,mb);pair('student_b_material','student_b',mb,ma)
    pair('teacher_a_material','teacher_a',ma,mb);pair('teacher_b_material','teacher_b',mb,ma)
    for name,path in [('learning_path', 'learning/offerings/{}/path/'),('teaching_archive','teaching/v1/offerings/{}/archive-preview/'),('reconciliation','academic-suite/offerings/{}/reconciliation/')]:
        pair('teacher_a_'+name,'teacher_a',path.format(a),path.format(b))
        pair('teacher_b_'+name,'teacher_b',path.format(b),path.format(a))
    pair('student_a_learning_path','student_a',f'learning/offerings/{a}/path/',f'learning/offerings/{b}/path/')
    pair('student_b_learning_path','student_b',f'learning/offerings/{b}/path/',f'learning/offerings/{a}/path/')
    rows.extend([('anonymous_content',None,sa,(401,403)),('anonymous_material',None,ma,(401,403)),('admin_content_denied','admin',sa,(403,)),('admin_security_summary','admin','auth/security-summary/',(200,)),('student_security_summary','student_a','auth/security-summary/',(403,)),('teacher_security_summary','teacher_a','auth/security-summary/',(403,)),('wrong_submission_parent','teacher_a',f"assignments/{f['assignment_a']}/submissions/{f['submission_b']}/content/",denial)])
    return rows


def audit(f,read):
    f=validate_fixture(f);results=[]
    for role,expected_role in ROLES.items():
        status,body=read(role,'auth/me/',True)
        try:
            identity=json.loads(body)
            passed=status==200 and identity.get('role')==expected_role and identity.get('user_id')==f[role] and identity.get('account_status')=='ACTIVE'
        except (ValueError,TypeError,AttributeError):passed=False
        results.append({'case':role+'_identity','status':status,'pass':passed})
    identity_ok=all(r['pass'] for r in results)
    if identity_ok:
        for label,role,path,expected in cases(f):
            status,_=read(role,path,False)
            results.append({'case':label,'status':status,'pass':status in expected})
    passed=identity_ok and len(results)==5+len(cases(f)) and all(r['pass'] for r in results)
    return {'status':'PASS_SELECTED_NATIVE_READS' if passed else 'REVIEW','checks':results,'expected_checks':5+len(cases(f)),'identity_verified':identity_ok,'writes_performed':False,'note':'Selected GET status checks only; operator must establish synthetic fixture memberships and positive resource availability. No payloads or identifiers in report. Not a full penetration test.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--port',type=int,default=8002);p.add_argument('--confirm-synthetic-staging-read',action='store_true');a=p.parse_args()
    if not a.confirm_synthetic_staging_read or a.report.exists() or not 1024<=a.port<=65535:p.error('Explicit synthetic staging confirmation, fresh report and valid local port required.')
    try:f=validate_fixture(json.loads(a.fixture.read_text(encoding='utf-8-sig')))
    except (ValueError,OSError) as e:p.error(str(e))
    tokens={r:getpass.getpass(r+' access token: ') for r in ROLES}
    if any(not t or len(t)>8192 or any(c.isspace() for c in t) for t in tokens.values()) or len(set(tokens.values()))!=5:p.error('Five distinct valid bearer strings required.')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    base=f'http://127.0.0.1:{a.port}/api/'
    def read(role,path,identity):
        req=urllib.request.Request(base+path,headers={'Authorization':'Bearer '+tokens[role]} if role else {},method='GET')
        try:
            with opener.open(req,timeout=15) as r:return r.status,r.read(16385) if identity else b''
        except urllib.error.HTTPError as e:e.close();return e.code,b''
        except (OSError,ValueError):return 0,b''
    report=audit(f,read)
    with a.report.open('x',encoding='utf8') as out:json.dump(report,out,indent=2)
    print(report['status']);return int(report['status']!='PASS_SELECTED_NATIVE_READS')
if __name__=='__main__':sys.exit(main())
