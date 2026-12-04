"""Opt-in vulnerability scan of an existing local judge image, pinned to its image ID."""
import argparse,json,re,shutil,subprocess,sys
from pathlib import Path


def scan(image):
    if not re.fullmatch(r'edusphere-quiz-judge:[A-Za-z0-9_.-]{1,100}',image):raise ValueError('Explicit local Atlas judge tag required.')
    docker=shutil.which('docker');trivy=shutil.which('trivy')
    if not docker or not trivy:return {'status':'TOOL_NOT_INSTALLED'}
    try:
        r=subprocess.run([docker,'image','inspect','--format','{{.Id}}',image],capture_output=True,text=True,timeout=15,check=True)
        digest=r.stdout.strip()
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',digest):return {'status':'IMAGE_ID_INVALID'}
        r=subprocess.run([trivy,'image','--image-src','docker','--scanners','vuln','--format','json','--timeout','5m',digest],capture_output=True,text=True,timeout=330)
        d=json.loads(r.stdout)
        if r.returncode!=0 or not isinstance(d.get('Results'),list) or not d['Results'] or d.get('Metadata',{}).get('ImageID')!=digest:return {'status':'INCOMPLETE','image_id':digest}
        counts={}
        for result in d['Results']:
            for vuln in result.get('Vulnerabilities') or []:
                severity=vuln.get('Severity','UNKNOWN');counts[severity]=counts.get(severity,0)+1
        return {'status':'REVIEW_FINDINGS' if sum(counts.values()) else 'NO_REPORTED_FINDINGS','image_id':digest,'counts':counts,'scan':d,'note':'Known vulnerabilities only; not a sandbox isolation or production security certification.'}
    except (OSError,ValueError,subprocess.SubprocessError,AttributeError,TypeError):return {'status':'INCOMPLETE'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-network',action='store_true');a=p.parse_args()
    if not a.confirm_network or a.report.exists():p.error('Explicit network approval and fresh report required.')
    try:r=scan(a.image)
    except ValueError as e:p.error(str(e))
    with a.report.open('x',encoding='utf8') as f:json.dump(r,f,indent=2)
    print(r['status']);return int(r['status']!='NO_REPORTED_FINDINGS')
if __name__=='__main__':sys.exit(main())
