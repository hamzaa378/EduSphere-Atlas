"""Opt-in fixed RC2-A native Docker acceptance and latency comparison.
No student data, source, external network, Oracle writes, or activation.
"""
import argparse, hashlib, json, statistics, subprocess, sys, time
from pathlib import Path
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Backend'))
from quiz import coding_judge as j
from quiz.structured_assessment import prepare_answer
from test_rc1_native_gate import PROFILES, IMAGE_IDS
from test_rc1d_native import POLICY_PROBE


def config(mode, expected='4', fixture='[2]'):
    c={'assessment_mode':mode,'languages':['ruby' if mode=='ruby_function' else 'python'],'tests':[{'input':fixture,'expected_output':expected,'hidden':True}]}
    if mode!='sqlite_select':c['function_signature']={'name':'twice','parameters':['n']}
    return c


def fixtures():
    table='{"tables":[{"name":"items","columns":["id"],"rows":[[1],[2]]}]}'
    sql=config('sqlite_select','[[2]]',table)
    yield 'Ruby return',config('ruby_function'),'def twice(n)\n n*2\nend',10,['pass']
    yield 'Ruby wrong return',config('ruby_function'),'def twice(n)\n n+3\nend',0,['wrong_output']
    yield 'Ruby invalid signature',config('ruby_function'),'def twice(x)\n x*2\nend',0,['runtime_error']
    yield 'Python rebound function',config('python_function'),'def twice(n): return n*2\ntwice = abs',0,['runtime_error']
    yield 'Python oversized result',config('python_function'),'def twice(n): return "x"*9000',0,['runtime_error']
    yield 'SQL count star',sql,'SELECT count(*) FROM items',10,['pass']
    yield 'SQL undeclared row identifier',sql,'SELECT rowid FROM items',0,['runtime_error']
    yield 'SQL catalog denied',sql,'SELECT name FROM sqlite_master',0,['runtime_error']
    yield 'SQL mutation denied',sql,'UPDATE items SET id=3',0,['runtime_error']
    yield 'SQL multi-statement denied',sql,'SELECT count(*) FROM items; SELECT 1',0,['runtime_error']
    yield 'SQL result bound',config('sqlite_select','[]',json.dumps({'tables':[{'name':'items','columns':['id','v'],'rows':[[1,'x'*1000],[2,'y'*1000]]}]})), 'SELECT a.v,b.v,a.v,b.v,a.v FROM items a,items b',0,['runtime_error']

POLICY=[('Sandbox policy',POLICY_PROBE,'success','POLICY_OK'),
        ('Writable temp only', 'from pathlib import Path\np=Path("/tmp/atlas_fixed_acceptance.txt")\np.write_text("ok")\nprint(p.read_text())','success','ok'),
        ('Bounded output','print("x"*40000)','output_limit',None),
        ('Bounded time','import time\ntime.sleep(5)','time_limit',None)]
BENCH=[('python','print(int(input())*2)'),('c','#include <stdio.h>\nint main(void){int n;if(scanf("%d",&n)!=1)return 1;printf("%d\\n",n*2);return 0;}'),('typescript','const fs=require("fs");const n=Number(fs.readFileSync(0,"utf8"));console.log(n*2);')]


def manifest_digest():
    p=ROOT/'SOURCE_SHA256.txt';raw=p.read_bytes();seen=set()
    for line in raw.decode('utf-8').splitlines():
        digest,name=line.split('  ',1);path=ROOT/name
        if name in seen or Path(name).is_absolute() or '..' in Path(name).parts or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise RuntimeError('Invalid or changed source manifest entry')
        seen.add(name)
    return hashlib.sha256(raw).hexdigest(),len(seen)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--prepare-only',action='store_true');p.add_argument('--repeats',type=int,choices=(1,2,3),default=2);a=p.parse_args()
    cases=list(fixtures())
    for label,c,src,_,_ in cases:prepare_answer(j.validate_config(c),{'language':c['languages'][0],'code':src})
    for _,src,_,_ in POLICY:compile(src,'fixed_fixture','exec')
    if a.prepare_only:
        a.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','structured_scenarios':len(cases),'policy_scenarios':len(POLICY),'benchmark_languages':len(BENCH)},indent=2),encoding='utf-8');print('PASS: RC2-A native fixtures prepared; Docker not executed');return 0
    digest,count=manifest_digest();image=PROFILES[0][1]
    actual=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True,timeout=30).strip()
    if actual!=IMAGE_IDS[0]:raise RuntimeError('Trusted standard judge image differs from RC1 baseline')
    from django.conf import settings
    settings.configure(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE=image,QUIZ_JUDGE_STRUCTURED_ASSESSMENTS=True,QUIZ_JUDGE_ISOLATED_CASES=True)
    rows=[]
    for label,c,src,marks,outcomes in cases:
        start=time.monotonic();details=[]
        try:
            score,_,_=j.evaluate_code(json.dumps(c),json.dumps({'language':c['languages'][0],'code':src}),10,instructor_diagnostics=details)
            actual_outcomes=[d['outcome'] for d in details];passed=score==Decimal(marks) and actual_outcomes==outcomes
            row={'scenario':label,'pass_':passed,'marks':str(score),'outcomes':actual_outcomes}
        except (j.JudgeUnavailable,j.CodingConfigurationError):row={'scenario':label,'pass_':False,'error':'Infrastructure or configuration failure'}
        row['elapsed_seconds']=round(time.monotonic()-start,3);rows.append(row);print(('PASS: ' if row['pass_'] else 'FAIL: ')+label,flush=True)
    for label,src,status,output in POLICY:
        start=time.monotonic()
        try:
            r=j.run_custom_code('python',src,'',runtime_profile='standard');ok=r['status']==status and (output is None or r['stdout'].strip()==output)
            row={'scenario':label,'pass_':ok,'status':r['status']}
        except j.JudgeUnavailable:row={'scenario':label,'pass_':False,'error':'Infrastructure failure'}
        row['elapsed_seconds']=round(time.monotonic()-start,3);rows.append(row);print(('PASS: ' if row['pass_'] else 'FAIL: ')+label,flush=True)
    benchmarks=[]
    for lang,src in BENCH:
        c={'languages':[lang],'tests':[{'input':str(n),'expected_output':str(n*2),'weight':1} for n in (5,0,-3)]}
        ans=json.dumps({'language':lang,'code':src});timings={'batch':[],'isolated':[]};passed=True
        for _ in range(a.repeats):
            for mode in timings:
                settings.QUIZ_JUDGE_ISOLATED_CASES=mode=='isolated';start=time.monotonic()
                try:score,correct,_=j.evaluate_code(json.dumps(c),ans,10);passed=passed and score==10 and correct
                except j.JudgeUnavailable:passed=False
                timings[mode].append(round(time.monotonic()-start,3))
        benchmarks.append({'language':lang,'pass_':bool(passed),'samples':timings,'batch_median_seconds':statistics.median(timings['batch']),'isolated_median_seconds':statistics.median(timings['isolated']),'isolated_max_seconds':max(timings['isolated'])})
    passed=all(r['pass_'] for r in rows+benchmarks)
    final_digest,final_count=manifest_digest();passed=passed and (digest,count)==(final_digest,final_count)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'FAIL','source_manifest_sha256':digest,'source_files':count,'image_id':actual,'results':rows,'benchmarks':benchmarks,'repeats':a.repeats,'features_activated':False},indent=2),encoding='utf-8')
    print('PASS: RC2-A native gate' if passed else 'FAIL: RC2-A native gate');return int(not passed)
if __name__=='__main__':sys.exit(main())
