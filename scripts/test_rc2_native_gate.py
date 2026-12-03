"""RC2 native acceptance: existing 91 checks + 15 structured/security + 4 policy.
Optional Redis/Oracle/browser gates remain separately opt-in. No grade writes.
"""
import argparse,json,subprocess,sys
from pathlib import Path
from test_rc1_native_gate import run_gate as run_rc1,IMAGE_IDS
ROOT=Path(__file__).resolve().parents[1]


def validate_extra(data,count,*,benchmark=False):
    if data.get('status')!='PASS' or data.get('image_id')!=IMAGE_IDS[0]:return False
    rows=data.get('results')
    if not isinstance(rows,list) or len(rows)!=count or not all(isinstance(r,dict) and r.get('pass_') is True for r in rows):return False
    if benchmark:
        b=data.get('benchmarks');return data.get('features_activated') is False and isinstance(b,list) and len(b)==3 and all(isinstance(r,dict) and r.get('pass_') is True for r in b) and {r.get('language') for r in b}=={'python','c','typescript'}
    return True


def run_gate(directory,node):
    directory.mkdir(parents=True,exist_ok=False)
    base=run_rc1(directory/'rc1',node)
    if base.get('status')!='PASS_NATIVE_JUDGE_GATE':raise RuntimeError('RC1 gate incomplete.')
    for name,script,count,bench in [('rc2a','test_rc2a_native.py',15,True),('rc2c','test_rc2c_sandbox_native.py',4,False)]:
        report=directory/(name+'.json')
        with (directory/(name+'.log')).open('w',encoding='utf-8') as log:
            subprocess.run([sys.executable,str(ROOT/'scripts'/script),'--report',str(report)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=1800,check=True)
        if not validate_extra(json.loads(report.read_text(encoding='utf-8-sig')),count,benchmark=bench):raise RuntimeError('Incomplete native receipt: '+name)
        print('PASS: '+name,flush=True)
    summary={**base,'status':'PASS_RC2_NATIVE_JUDGE_GATE','rc2a_scenarios':15,'rc2c_scenarios':4,'total_native_outcomes':110,'benchmark_languages':3,'dependency_audit':'NOT_RUN','oracle_privileges':'NOT_RUN','oracle_restore':'NOT_RUN','features_activated':False}
    (directory/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');return summary


def prepare(directory,node):
    directory.mkdir(parents=True,exist_ok=False)
    subprocess.run([sys.executable,str(ROOT/'scripts/test_rc1_native_gate.py'),'--prepare-only','--report-directory',str(directory/'rc1'),'--node',node],check=True,cwd=ROOT)
    for name,script in [('rc2a','test_rc2a_native.py'),('rc2c','test_rc2c_sandbox_native.py'),('redis_auth','test_rc2c_auth_redis_native.py'),('redis_judge','test_rc2a_redis_native.py')]:
        subprocess.run([sys.executable,str(ROOT/'scripts'/script),'--prepare-only','--report',str(directory/(name+'.json'))],check=True,cwd=ROOT)
    (directory/'summary.json').write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','native_outcome_target':110,'redis':'PREPARED_NOT_EXECUTED','oracle':'NOT_RUN','browser':'NOT_RUN'},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report-directory',type=Path,required=True);p.add_argument('--node',default='node');p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    (prepare if a.prepare_only else run_gate)(a.report_directory.resolve(),a.node)
