"""Shared authentication admission and MFA replay test, fixed synthetic identities.
Requires optional Redis package and AUTH_REDIS_URL. No live account or live keys.
"""
import argparse,base64,json,multiprocessing as mp,os,sys,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Backend'))
SEED=base64.b32encode(b'12345678901234567890').decode()
USER={'user_id':17,'role':'ADMIN'}
TEST_JWT='test-only-mfa-signing-key-never-deploy'


def child(ns,kind,barrier,out):
    from django.conf import settings
    settings.configure(AUTH_REDIS_URL=os.environ['AUTH_REDIS_URL'],AUTH_REDIS_NAMESPACE=ns,ADMIN_MFA_REQUIRED=True,ADMIN_MFA_SECRETS={'17':SEED},JWT_SECRET=TEST_JWT)
    from accounts.shared_security import shared_allow,verify_mfa
    try:
        barrier.wait(timeout=20)
        if kind=='admission':ok=shared_allow([(('login','global'),3,60),(('login','identity','fixture'),10,60)])
        else:
            try:verify_mfa(USER,'287082',now=59);ok=True
            except ValueError:ok=False
        out.put(bool(ok))
    except Exception:out.put(None)


def run(ns,kind):
    ctx=mp.get_context('spawn');barrier=ctx.Barrier(6);out=ctx.Queue();procs=[ctx.Process(target=child,args=(ns,kind,barrier,out)) for _ in range(6)]
    try:
        for p in procs:p.start()
        rows=[out.get(timeout=35) for _ in procs]
        for p in procs:p.join(timeout=5)
        if any(r is None for r in rows) or any(p.exitcode!=0 for p in procs):raise RuntimeError('Worker failed')
        return sum(rows)
    finally:
        for p in procs:
            if p.is_alive():p.terminate();p.join(timeout=5)
        out.close();out.join_thread()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.report.exists():p.error('Choose a new report path.')
    if a.prepare_only:a.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','processes':6,'expected':{'admission':3,'mfa':1}},indent=2));return 0
    if not os.environ.get('AUTH_REDIS_URL'):p.error('Configure private test AUTH_REDIS_URL.')
    ns='atlas-rc2c-'+uuid.uuid4().hex;rows=[]
    from django.conf import settings
    settings.configure(AUTH_REDIS_URL=os.environ['AUTH_REDIS_URL'],AUTH_REDIS_NAMESPACE=ns,ADMIN_MFA_REQUIRED=True,ADMIN_MFA_SECRETS={'17':SEED},JWT_SECRET=TEST_JWT)
    from accounts.shared_security import _client,_version,_secret,namespace
    try:
        c=_client(os.environ['AUTH_REDIS_URL'])
        try:
            if not c.ping():raise RuntimeError('Redis unavailable')
        finally:c.close()
        for kind,expected in [('admission',3),('mfa',1)]:
            actual=run(ns,kind);rows.append({'scenario':kind,'actual':actual,'expected':expected,'pass_':actual==expected})
    except Exception:rows.append({'scenario':'infrastructure','pass_':False})
    finally:
        try:
            c=_client(os.environ['AUTH_REDIS_URL'])
            try:c.delete(namespace()+':mfa:'+_version(USER,_secret(USER))) # rate keys expire automatically
            finally:c.close()
        except Exception:rows.append({'scenario':'temporary key cleanup','pass_':False})
    passed=len(rows)==2 and all(r['pass_'] for r in rows)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'FAIL','results':rows,'processes':6},indent=2),encoding='utf-8');return int(not passed)
if __name__=='__main__':mp.freeze_support();sys.exit(main())
