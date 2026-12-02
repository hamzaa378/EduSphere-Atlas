"""Opt-in atomic Redis contention test, isolated random key namespace only.
Set QUIZ_JUDGE_REDIS_URL privately; install optional requirements first.
No application data, credentials, flush commands or application key mutation.
"""
import argparse,json,os,sys,uuid,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Backend'))
from core import judge_capacity as cap


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.prepare_only:
        a.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','scenarios':3},indent=2),encoding='utf-8');return 0
    url=os.environ.get('QUIZ_JUDGE_REDIS_URL','')
    if not url:p.error('Set QUIZ_JUDGE_REDIS_URL privately before running this opt-in test.')
    namespace='edusphere:judge:acceptance:'+uuid.uuid4().hex
    from django.conf import settings
    settings.configure(QUIZ_JUDGE_REDIS_URL=url,QUIZ_JUDGE_REDIS_NAMESPACE=namespace,QUIZ_JUDGE_GLOBAL_CONCURRENCY=2)
    rows=[];keys=[namespace+':rate:judge_exec:1',namespace+':active']
    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            start=threading.Barrier(12,timeout=20)
            def rate(_):start.wait();return cap.shared_rate('judge_exec',1,3,60)
            accepted=sum(pool.map(rate,range(12)))
        rows.append({'scenario':'Atomic shared principal admission','accepted':accepted,'expected':3,'pass_':accepted==3})
        # All contenders hold their slots until every contender has attempted
        # admission. The barrier is also entered by rejected contenders.
        start=threading.Barrier(8,timeout=20);finish=threading.Barrier(8,timeout=20)
        def contender(_):
            start.wait()
            entered=False
            try:
                with cap.sandbox_slot(30):
                    entered=True
                    finish.wait()
                    return True
            except cap.CapacityUnavailable:
                if not entered: finish.wait()
                return False
        with ThreadPoolExecutor(max_workers=8) as pool: admitted=sum(pool.map(contender,range(8)))
        rows.append({'scenario':'Atomic shared concurrent slots','accepted':admitted,'expected':2,'pass_':admitted==2})
        with cap.sandbox_slot(30):pass
        rows.append({'scenario':'Released slot reusable','pass_':True})
    except Exception:
        rows.append({'scenario':'Redis connection or contention check','pass_':False})
    finally:
        try:
            client=cap._client(url)
            try:client.delete(*keys)
            finally:client.close()
        except Exception:rows.append({'scenario':'Temporary test-key cleanup','pass_':False})
    passed=len(rows)==3 and all(r['pass_'] for r in rows)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'FAIL','results':rows},indent=2),encoding='utf-8')
    print('PASS: shared Redis admission' if passed else 'FAIL: shared Redis admission; inspect report privately')
    return int(not passed)

if __name__=='__main__':sys.exit(main())
