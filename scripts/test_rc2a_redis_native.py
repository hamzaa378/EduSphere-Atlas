"""Optional multi-process Redis admission acceptance, fresh random namespace.
Set QUIZ_JUDGE_REDIS_URL privately and install optional Redis requirements.
No live application keys are accessed. No credentials are emitted.
"""
import argparse,json,multiprocessing as mp,os,sys,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Backend'))
from core import judge_capacity as cap


def child(namespace,kind,start,finish,out):
    from django.conf import settings
    settings.configure(QUIZ_JUDGE_REDIS_URL=os.environ['QUIZ_JUDGE_REDIS_URL'],QUIZ_JUDGE_REDIS_NAMESPACE=namespace,QUIZ_JUDGE_GLOBAL_CONCURRENCY=2)
    try:
        start.wait(timeout=20)
        if kind=='rate':
            accepted=cap.shared_rate('judge_exec',1,3,60)
        else:
            entered=False
            try:
                with cap.sandbox_slot(30):
                    entered=True;finish.wait(timeout=20);accepted=True
            except cap.CapacityUnavailable:
                if entered:raise
                finish.wait(timeout=20);accepted=False
        out.put({'ok':True,'accepted':accepted})
    except Exception:out.put({'ok':False,'accepted':False})


def contend(namespace,kind):
    ctx=mp.get_context('spawn');start=ctx.Barrier(6);finish=ctx.Barrier(6);out=ctx.Queue();procs=[ctx.Process(target=child,args=(namespace,kind,start,finish,out)) for _ in range(6)]
    try:
        for p in procs:p.start()
        rows=[out.get(timeout=35) for _ in procs]
        for p in procs:p.join(timeout=5)
        if not all(r['ok'] for r in rows) or any(p.exitcode!=0 for p in procs):raise RuntimeError('Child contention failed')
        return sum(r['accepted'] for r in rows)
    finally:
        for p in procs:
            if p.is_alive():p.terminate();p.join(timeout=5)
        out.close();out.join_thread()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.prepare_only:a.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','processes':6,'scenarios':3},indent=2),encoding='utf-8');return 0
    url=os.environ.get('QUIZ_JUDGE_REDIS_URL','')
    if not url:p.error('Set QUIZ_JUDGE_REDIS_URL privately.')
    namespace='edusphere:judge:rc2a-acceptance:'+uuid.uuid4().hex;rows=[]
    try:
        for kind,expected in [('rate',3),('slot',2)]:
            actual=contend(namespace,kind);rows.append({'scenario':kind,'expected':expected,'actual':actual,'pass_':actual==expected})
        client=cap._client(url)
        try:rows.append({'scenario':'All successful leases released','pass_':client.zcard(namespace+':active')==0})
        finally:client.close()
    except Exception:rows.append({'scenario':'Contention failed','pass_':False})
    finally:
        try:
            client=cap._client(url)
            try:client.delete(namespace+':active',namespace+':rate:judge_exec:1')
            finally:client.close()
        except Exception:rows.append({'scenario':'Temporary key cleanup failed','pass_':False})
    passed=len(rows)==3 and all(r['pass_'] for r in rows)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'FAIL','processes':6,'results':rows},indent=2),encoding='utf-8');return int(not passed)
if __name__=='__main__':mp.freeze_support();sys.exit(main())
