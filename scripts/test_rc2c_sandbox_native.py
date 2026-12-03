"""Bounded defensive sandbox acceptance with fixed benign programs only.
No network targets, breakout attempts, student data or host mounts.
"""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Backend'))
from test_rc1_native_gate import PROFILES,IMAGE_IDS
from test_rc1d_native import POLICY_PROBE
from quiz import coding_judge as j
CASES=[('existing policy',POLICY_PROBE,'POLICY_OK'),
 ('temporary file roundtrip','from pathlib import Path\np=Path("/tmp/atlas_rc2c_fixture.txt")\np.write_text("fixture")\nprint(p.read_text())','fixture'),
 ('fresh temporary state','from pathlib import Path\nprint("clean" if not Path("/tmp/atlas_rc2c_fixture.txt").exists() else "unexpected")','clean'),
 ('no database or app credentials in environment','import os\nkeys=("ODBC_PASSWORD","ODBC_CONNECTION_STRING","JWT_SECRET","DJANGO_SECRET_KEY","AUTH_REDIS_URL","ADMIN_MFA_SECRETS_JSON")\nprint("clean" if not any(k in os.environ for k in keys) else "unexpected")','clean')]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.report.exists():p.error('Choose a fresh report path.')
    for _,source,_ in CASES:compile(source,'trusted_fixture','exec')
    if a.prepare_only:a.report.write_text(json.dumps({'status':'PREPARED_NOT_EXECUTED','scenarios':len(CASES)},indent=2));return 0
    from django.conf import settings
    image=PROFILES[0][1];image_id=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],timeout=30,text=True).strip()
    if image_id!=IMAGE_IDS[0]:raise RuntimeError('Trusted image identity mismatch.')
    settings.configure(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE=image)
    rows=[]
    for label,src,expected in CASES:
        try:r=j.run_custom_code('python',src,'',runtime_profile='standard');ok=r['status']=='success' and r['stdout'].strip()==expected
        except j.JudgeUnavailable:ok=False
        rows.append({'scenario':label,'pass_':ok})
    passed=all(r['pass_'] for r in rows)
    a.report.write_text(json.dumps({'status':'PASS' if passed else 'FAIL','image_id':image_id,'results':rows,'note':'Bounded policy acceptance only, not comprehensive penetration testing.'},indent=2));return int(not passed)
if __name__=='__main__':sys.exit(main())
