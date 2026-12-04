"""Generate offline Migration 35 preparation or compare count evidence. No Oracle writes."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Backend'))
from core.rc3g2_database import source_plan,compare_counts,sha

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--before',type=Path);p.add_argument('--after',type=Path);p.add_argument('--dump',type=Path);p.add_argument('--dump-sha256');a=p.parse_args()
    if a.report.exists() or bool(a.before)!=bool(a.after) or bool(a.dump)!=bool(a.dump_sha256):p.error('Fresh report and paired evidence arguments required')
    result=source_plan(ROOT)
    if a.before:
        result['count_comparison']=compare_counts(json.loads(a.before.read_text(encoding='utf-8-sig')),json.loads(a.after.read_text(encoding='utf-8-sig')))
    if a.dump:
        if not a.dump.is_file() or a.dump.stat().st_size==0:raise ValueError('Missing or empty dump')
        digest=sha(a.dump)
        result['dump_integrity']={'status':'MATCH_BYTES_ONLY' if digest==a.dump_sha256.lower() else 'REVIEW','sha256':digest,'size_bytes':a.dump.stat().st_size}
    result['restore_verified']=False
    with a.report.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(result['status']);return int(any(result.get(k,{}).get('status')=='REVIEW' for k in ('count_comparison','dump_integrity')))
if __name__=='__main__':sys.exit(main())
