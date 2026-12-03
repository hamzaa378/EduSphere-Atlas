"""Opt-in network vulnerability audit of staged runtime and exact npm lockfile.
No installation, automatic fixes or source upload. Audit providers receive
package names and versions. Preserve reports locally; review before sharing.
"""
import argparse,json,subprocess,sys,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def run(cmd,cwd):
    try:
        r=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
        data=json.loads(r.stdout)
        return r.returncode,data
    except (OSError,subprocess.TimeoutExpired,ValueError):return None,None


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--site-packages',type=Path,required=True,help='Staged runtime site-packages, not an unrelated environment.');p.add_argument('--confirm-network',action='store_true');a=p.parse_args()
    if not a.confirm_network or a.report.exists() or not a.site_packages.is_dir():p.error('Explicit network approval, runtime site-packages and fresh report required.')
    audit=shutil.which('pip-audit');npm=shutil.which('npm.cmd') or shutil.which('npm');rows={}
    if audit:
        code,data=run([audit,'--path',str(a.site_packages.resolve()),'--format','json','--progress-spinner','off'],ROOT)
        rows['python']={'exit':code,'status':'COMPLETED' if isinstance(data,dict) and isinstance(data.get('dependencies'),list) and code in (0,1) and not any(x.get('skip_reason') for x in data['dependencies']) else 'INCOMPLETE','report':data}
    else:rows['python']={'status':'TOOL_NOT_INSTALLED'}
    if npm:
        code,data=run([npm,'audit','--package-lock-only','--json','--ignore-scripts','--fetch-retries=0','--fetch-timeout=15000'],ROOT/'Frontend')
        rows['npm']={'exit':code,'status':'COMPLETED' if isinstance(data,dict) and 'metadata' in data and 'vulnerabilities' in data and 'error' not in data and code in (0,1) else 'INCOMPLETE','report':data if isinstance(data,dict) and 'metadata' in data else None}
    else:rows['npm']={'status':'TOOL_NOT_INSTALLED'}
    complete=all(r['status']=='COMPLETED' for r in rows.values());clean=complete and all(r['exit']==0 for r in rows.values())
    result={'status':'PASS_NO_REPORTED_VULNERABILITIES' if clean else 'REVIEW_FINDINGS' if complete else 'INCOMPLETE','audits':rows,'note':'Known advisory coverage only; judge OS packages and runtime containers require a separate image scanner.'}
    a.report.write_text(json.dumps(result,indent=2),encoding='utf-8');print(result['status']);return int(not clean)
if __name__=='__main__':sys.exit(main())
