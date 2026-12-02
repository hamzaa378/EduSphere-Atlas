"""RC1-D native acceptance: fixed trusted fixtures only, no real student data.
This is a bounded functional and sandbox-policy smoke gate, not a pen test.
"""
import argparse,json,sys
from pathlib import Path
from decimal import Decimal
from time import monotonic
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Backend'))
from quiz import coding_judge as j
from quiz.structured_assessment import prepare_answer
from quiz.verdict_summary import read_verdict_counts


def specs():
    def t(inp,out,weight=1):return {'input':inp,'expected_output':out,'weight':weight,'hidden':True}
    f={'assessment_mode':'python_function','function_signature':{'name':'twice','parameters':['n']},'languages':['python'],'tests':[t('[2]','4'),t('[-3]','-6')]}
    yield 'Python function signature and return',f,'def twice(n):\n return n*2',Decimal('10'),['pass','pass']
    yield 'Python wrong return',f,'def twice(n):\n return n+2',Decimal('5'),['pass','wrong_output']
    yield 'Python invalid signature',f,'def twice(x):\n return x*2',Decimal('0'),[]
    fixture=json.dumps({'tables':[{'name':'items','columns':['id','qty'],'rows':[[1,3],[2,5]]}]})
    sql={'assessment_mode':'sqlite_select','languages':['python'],'tests':[t(fixture,'[[8]]')]}
    yield 'SQLite aggregate',sql,'SELECT SUM(qty) FROM items',Decimal('10'),['pass']
    yield 'SQLite read-only rejection',sql,'UPDATE items SET qty=0',Decimal('0'),['runtime_error']
    yield 'SQLite one-statement rejection',sql,'SELECT SUM(qty) FROM items; SELECT 1',Decimal('0'),['runtime_error']
    sql2={**sql,'tests':[t(fixture,'[[2],[1]]')]}
    yield 'SQLite result order',sql2,'SELECT id FROM items ORDER BY id DESC',Decimal('10'),['pass']


# Benign inspection of the container's own identity and restrictions. No access
# attempts against the host, external network, other containers or credentials.
POLICY_PROBE='''import os, socket, resource
status=dict(line.split(":",1) for line in open("/proc/self/status") if ":" in line)
assert os.getuid()==10001
assert int(status["CapEff"].strip(),16)==0
assert status["NoNewPrivs"].strip()=="1"
assert os.statvfs("/").f_flag & os.ST_RDONLY
assert {name for _,name in socket.if_nameindex()}=={"lo"}
assert resource.getrlimit(resource.RLIMIT_NOFILE)[0]<=64
assert resource.getrlimit(resource.RLIMIT_CORE)[0]==0
print("POLICY_OK")
'''


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',default='edusphere-quiz-judge:atlas-preview3');p.add_argument('--report',type=Path,required=True);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if not a.image or a.image.startswith('-') or any(c.isspace() for c in a.image):p.error('Invalid trusted image')
    cases=list(specs())
    for label,config,source,_,outcomes in cases:
        clean=j.validate_config(config)
        if outcomes:prepare_answer(clean,{'language':'python','code':source})
    compile(POLICY_PROBE,'policy_fixture','exec')
    if a.prepare_only:
        a.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','structured_scenarios':len(cases),'policy_scenarios':3,'scenarios':len(cases)+3},indent=2),encoding='utf-8');print('PASS: 10 RC1-D native scenarios prepared; Docker not executed');return 0
    from django.conf import settings
    settings.configure(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE=a.image,QUIZ_JUDGE_STRUCTURED_ASSESSMENTS=True,QUIZ_JUDGE_ISOLATED_CASES=True)
    rows=[]
    for label,config,source,expected,outcomes in cases:
        start=monotonic();details=[]
        try:
            marks,_,note=j.evaluate_code(json.dumps(config),json.dumps({'language':'python','code':source}),10,instructor_diagnostics=details)
            actual=[d['outcome'] for d in details];counts=read_verdict_counts(note)
            valid=marks==expected and actual==outcomes and (counts is not None if outcomes else counts is None)
            row={'scenario':label,'pass_':valid,'actual_marks':str(marks),'expected_marks':str(expected),'outcomes':actual}
        except (j.JudgeUnavailable,j.CodingConfigurationError) as exc:row={'scenario':label,'pass_':False,'error':str(exc)}
        row['elapsed_seconds']=round(monotonic()-start,3);rows.append(row);print(('PASS: ' if row['pass_'] else 'FAIL: ')+label,flush=True)
    for label,source,status,output in [('Container policy inspection',POLICY_PROBE,'success','POLICY_OK'),('Bounded runtime','import time\ntime.sleep(5)','time_limit',None),('Bounded output','print("x"*40000)','output_limit',None)]:
        start=monotonic()
        try:
            result=j.run_custom_code('python',source,'',runtime_profile='standard')
            passed=result['status']==status and (output is None or result['stdout'].strip()==output) and len(result['stdout'])<=32768
            row={'scenario':label,'pass_':passed,'actual_status':result['status'],'expected_status':status}
        except (j.JudgeUnavailable,j.CodingConfigurationError) as exc:row={'scenario':label,'pass_':False,'error':str(exc)}
        row['elapsed_seconds']=round(monotonic()-start,3);rows.append(row);print(('PASS: ' if row['pass_'] else 'FAIL: ')+label,flush=True)
    passed=sum(r['pass_'] for r in rows);a.report.write_text(json.dumps({'status':'PASS' if passed==len(rows) else 'FAIL','scenarios':len(rows),'passed':passed,'results':rows},indent=2),encoding='utf-8');return int(passed!=len(rows))

if __name__=='__main__':sys.exit(main())
