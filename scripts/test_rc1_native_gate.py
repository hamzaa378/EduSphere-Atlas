"""Run fixed native RC1 judge gates with existing, locally configured images.
No image builds/pulls, academic data, Oracle writes, or feature activation.
"""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PROFILES=(('standard','edusphere-quiz-judge:atlas-preview3',18),('teaching-libraries','edusphere-quiz-judge:atlas-preview3-libs',6),('data-science','edusphere-quiz-judge:atlas-preview3-ds',1))
IMAGE_IDS=('sha256:24b4ae982f80e17b971fc47b2e998c6c5b732e65eb8b8391f629817018e7277f','sha256:051b4a602243d79b4da8e9ddf24c08b8257d40b8b6ab2a99afe9022a404b793f','sha256:ab418281df7f29104fc761a2265e27f43181454d8766097c7aca7cdca62d4211')

def run_gate(directory,node):
    directory.mkdir(parents=True,exist_ok=False)
    if subprocess.check_output(['docker','info','--format','{{.OSType}}'],text=True,timeout=30).strip()!='linux':raise RuntimeError('Docker Linux engine required.')
    for (_,image,_),expected in zip(PROFILES,IMAGE_IDS):
        actual=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True,timeout=30).strip()
        if actual!=expected:raise RuntimeError('Judge image differs from verified Preview 7 baseline: '+image)
    rows=[]
    def invoke(name,script,args,check):
        report=directory/(name+'.json');log=directory/(name+'.log')
        with log.open('w',encoding='utf-8') as out:
            subprocess.run([sys.executable,str(ROOT/'scripts'/script),*args,'--report',str(report)],cwd=ROOT,stdout=out,stderr=subprocess.STDOUT,check=True,timeout=1800)
        data=json.loads(report.read_text(encoding='utf-8-sig'))
        if not check(data):raise RuntimeError('Unexpected native acceptance receipt: '+name)
        rows.append(name);print('PASS: '+name,flush=True)
    def results(d,n):return isinstance(d.get('results'),list) and len(d['results'])==n and all(r.get('pass_') is True for r in d['results'])
    for profile,image,count in PROFILES:
        invoke(profile,'test_judge_native.py',['--image',image,'--profile',profile],lambda d,n=count:results(d,n))
    standard=PROFILES[0][1]
    invoke('modular_starters','test_starters_native.py',['--node',node,'--image',standard],lambda d:d.get('status')=='PASS' and d.get('languages')==10 and d.get('expected_cases')==30 and d.get('passed_cases')==30 and results(d,10))
    invoke('isolated_judge','test_isolated_judge_native.py',['--image',standard],lambda d:d.get('status')=='PASS' and d.get('scenarios')==19 and d.get('passed_scenarios')==19 and d.get('expected_cases')==26 and d.get('passed_cases')==26 and results(d,19))
    invoke('structured_assessments','test_rc1d_native.py',['--image',standard],lambda d:d.get('status')=='PASS' and d.get('scenarios')==10 and d.get('passed')==10 and results(d,10))
    summary={'status':'PASS_NATIVE_JUDGE_GATE','completed':rows,'legacy_judge_scenarios':25,'modular_cases':30,'isolated_case_outcomes':26,'structured_and_policy_scenarios':10,'redis':'NOT_RUN','oracle_concurrency':'NOT_RUN','live_ui':'NOT_RUN','features_activated':False}
    (directory/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');return summary

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report-directory',type=Path,required=True);p.add_argument('--node',default='node');p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.prepare_only:
        a.report_directory.mkdir(parents=True,exist_ok=False)
        for name,script in [('isolated','test_isolated_judge_native.py'),('structured','test_rc1d_native.py')]:
            subprocess.run([sys.executable,str(ROOT/'scripts'/script),'--prepare-only','--report',str(a.report_directory/(name+'.json'))],check=True,cwd=ROOT)
        print('PASS: native fixture preparation only; Docker not executed');return 0
    run_gate(a.report_directory.resolve(),a.node);return 0
if __name__=='__main__':sys.exit(main())
