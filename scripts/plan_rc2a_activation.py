"""Verify a local RC2-A receipt and print an opt-in staging activation plan.
Does NOT edit configuration or activate features. The receipt is local operator
 evidence, not cryptographic attestation. Never use for untrusted deployments.
"""
import argparse, json, math, subprocess
from pathlib import Path
from test_rc2a_native import manifest_digest,fixtures,POLICY,BENCH
from test_rc1_native_gate import IMAGE_IDS,PROFILES


def validate(receipt,digest,count,limit):
    if receipt.get('status')!='PASS' or receipt.get('features_activated') is not False or receipt.get('source_manifest_sha256')!=digest or receipt.get('source_files')!=count or receipt.get('image_id')!=IMAGE_IDS[0]:raise ValueError('Receipt is not a passing result for this exact source and image.')
    expected=[x[0] for x in fixtures()]+[x[0] for x in POLICY];rows=receipt.get('results',[])
    if [r.get('scenario') for r in rows]!=expected or any(r.get('pass_') is not True for r in rows):raise ValueError('Incomplete or failed native scenario receipt.')
    benches=receipt.get('benchmarks',[])
    if [r.get('language') for r in benches]!=[x[0] for x in BENCH] or any(r.get('pass_') is not True for r in benches):raise ValueError('Incomplete benchmark receipt.')
    repeats=receipt.get('repeats')
    if type(repeats) is not int or repeats not in (2,3):raise ValueError('Use at least two repetitions for activation planning.')
    for row in benches:
        samples=row.get('samples',{});times=samples.get('isolated',[]);batch=samples.get('batch',[])
        if len(times)!=repeats or len(batch)!=repeats or any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in times+batch) or max(times)>limit:raise ValueError('Benchmark exceeds selected latency budget or has invalid samples.')
    return {'QUIZ_JUDGE_ISOLATED_CASES':'true','QUIZ_JUDGE_ISOLATED_DATA_SCIENCE_CASES':'false','QUIZ_JUDGE_STRUCTURED_ASSESSMENTS':'false','QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY':'false'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--max-three-case-seconds',type=float,required=True);p.add_argument('--confirm-staging',action='store_true');a=p.parse_args()
    if not a.confirm_staging or not math.isfinite(a.max_three_case_seconds) or not 0<a.max_three_case_seconds<=90:p.error('Explicit staging confirmation and 0–90 second latency budget required.')
    digest,count=manifest_digest();receipt=json.loads(a.receipt.read_text(encoding='utf-8-sig'));plan=validate(receipt,digest,count,a.max_three_case_seconds)
    image=subprocess.check_output(['docker','image','inspect',PROFILES[0][1],'--format','{{.Id}}'],text=True,timeout=30).strip()
    if image!=IMAGE_IDS[0]:raise RuntimeError('Current standard image differs from receipt.')
    print('PASS: staging isolated-grading plan only; no configuration modified. Keep RC1 intact.')
    for k,v in plan.items():print(k+'='+v)
    print('Data science, structured modes, verdict-history writes and Redis require separate acceptance.')
if __name__=='__main__':main()
