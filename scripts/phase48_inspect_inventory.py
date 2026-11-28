"""Parse SQL*Plus evidence; fail closed on partial or unhealthy schema."""
import argparse
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Backend'))
from administration.phase48_inventory import owner_stage,compare_upgrade

META={'DATAPUMP_JOBS','INVALID_OBJECTS','CONSTRAINTS_REVIEW','DISABLED_TRIGGERS'}

def parse_inventory(raw):
    if raw.count('PASS: PHASE48_OWNER_INVENTORY_COMPLETE')!=1 or re.search(r'\b(?:ORA|SP2|PLS)-\d+',raw):
        raise ValueError('Incomplete inventory or SQL error')
    counts={}; markers=set(); meta={}
    for line in raw.splitlines():
        line=line.strip()
        if line.startswith(('TABLE|','META|')):
            match=re.fullmatch(r'(TABLE|META)\|([A-Z0-9_$#]+)\|([0-9]+)',line)
            if not match:raise ValueError('Malformed inventory row')
            target=counts if match[1]=='TABLE' else meta
            if match[2] in target:raise ValueError('Duplicate inventory row')
            target[match[2]]=int(match[3])
        elif line.startswith('MARKER|'):
            if not re.fullmatch(r'MARKER\|[A-Z0-9_]+',line) or line[7:] in markers:raise ValueError('Malformed/duplicate marker')
            markers.add(line[7:])
    if set(meta)!=META or any(meta.values()):raise ValueError('Owner metadata needs review: '+str(meta))
    return owner_stage(counts,markers),counts

def main():
    p=argparse.ArgumentParser();p.add_argument('inventory',type=Path);p.add_argument('--before',type=Path);p.add_argument('--expect',type=int,choices=range(26,31));args=p.parse_args()
    try:
        stage,counts=parse_inventory(args.inventory.read_text(encoding='utf-8-sig',errors='replace'))
        if args.expect is not None and stage!=args.expect:raise ValueError('Unexpected stage')
        if args.before:
            prior,old=parse_inventory(args.before.read_text(encoding='utf-8-sig',errors='replace'))
            if stage!=prior+1:raise ValueError('Nonsequential upgrade')
            compare_upgrade(old,counts,stage)
            print('PASS: Existing table counts unchanged; newly added tables empty.')
        print(f'CANDIDATE_STAGE|{stage}');print(f'OWNER_TABLES|{len(counts)}')
    except (ValueError,OSError) as e:
        print('REVIEW: '+str(e),file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
