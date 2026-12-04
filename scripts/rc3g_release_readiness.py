"""Offline source audit and native acceptance plan; never invokes native tools."""
import argparse,ast,hashlib,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Backend'))
from core.rc3g_schema import CANDIDATES,TABLES,SEQUENCES,baseline_tables

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def source_audit(root=ROOT):
    root=Path(root); entries={};errors=[]
    for line in (root/'SOURCE_SHA256.txt').read_text(encoding='utf8').splitlines():
        digest,sep,name=line.partition('  ')
        p=root/name
        if not sep or not re.fullmatch('[0-9a-f]{64}',digest) or name in entries or not p.resolve().is_relative_to(root.resolve()) or p.is_symlink():raise ValueError('Invalid manifest entry')
        entries[name]=digest
        if not p.is_file() or sha(p)!=digest:errors.append(name)
    actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and not any(x in p.relative_to(root).parts for x in ('.git','node_modules','__pycache__','.venv','dist')) and p.name!='SOURCE_SHA256.txt'}
    missing=sorted(actual-set(entries)); stale=sorted(set(entries)-actual)
    if missing or stale:errors.extend(missing+stale)
    ddl=(root/'Database/install.sql').read_text(encoding='utf-8-sig')
    base=set(re.findall(r'^CREATE TABLE\s+(\w+)\s*\(',ddl,re.M|re.I))
    candidates=[]
    for c in CANDIDATES:
        p=root/'Database/candidates'/c.script;s=p.read_text(encoding='utf8')
        tables=set(re.findall(r'^CREATE TABLE\s+(\w+)\s*\(',s,re.M|re.I));seq=set(re.findall(r'^CREATE SEQUENCE\s+(\w+)',s,re.M|re.I))
        ok=tables==set(c.tables) and seq==set(c.sequences) and 'WHENEVER SQLERROR EXIT' in s and not re.search(r'^\s*(DROP|TRUNCATE|DELETE)\b',s,re.M|re.I)
        if not ok:errors.append(c.script)
        candidates.append({'script':c.script,'sha256':sha(p),'tables':sorted(tables),'sequences':sorted(seq),'flags':list(c.flags),'contract_matches':ok})
    if len(base)!=76 or base&TABLES or base!=baseline_tables():errors.append('baseline table inventory')
    for p in (root/'Backend').rglob('*.py'):
        try:ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p))
        except (SyntaxError,UnicodeError):errors.append(p.relative_to(root).as_posix())
    return {'status':'PASS_SOURCE_AUDIT' if not errors else 'FAIL_SOURCE_AUDIT','manifest_entries':len(entries),'errors':errors,'baseline_tables':len(base),'candidate_tables':len(TABLES),'candidate_sequences':len(SEQUENCES),'candidates':candidates,'activation_approved':False}

NATIVE_GATES=(
 ('rc3g3_recovery','Backend/accounts/management/commands/set_lms_password.py','Disposable active account; operator identity checks and session revocation; no default execution'),
 ('rc3g3_mfa_candidate','Backend/accounts/management/commands/prepare_admin_mfa.py','Offline candidate, coordinated staging activation and replay/revocation tests'),
 ('rc3g3_review','Backend/core/management/commands/security_review.py','Private disposable state lifecycle; no automatic review writes'),
 ('rc3g3_redis_metadata','Backend/core/management/commands/audit_shared_services.py','Explicit read-only Redis metadata probe; restart and failover tests separate'),
 ('rc3g3_queue_maintenance','Backend/quiz/management/commands/maintain_lab_queue.py','Disposable practice queue; stale leases fenced; container cleanup separate'),
 ('rc3g3_health_benchmark','scripts/rc3g3_http_benchmark.py','Bounded loopback health benchmark; not LMS load acceptance'),
 ('rc3g3_container_audit','scripts/rc3g3_container_audit.py','Opt-in network vulnerability scan, existing image only'),
 ('rc3g3_tls_ingress','deploy/nginx-rc3g3.conf.example','Example only; native configuration and TLS acceptance required'),
 ('rc3g2_owner_app_metadata','Backend/scripts/rc3g2_db_audit.py','Separate read-only owner and app sessions; metadata and source grant drift'),
 ('rc3g2_read_benchmark','Backend/scripts/rc3g2_read_benchmark.py','Synthetic staging bounded query latency'),
 ('rc3g2_migration_plan','scripts/rc3g2_migration_plan.py','Offline candidate plan and optional evidence comparison; no activation'),
 ('oracle_inventory','Backend/scripts/rc3g_inventory.py','Read-only Migration 34 inventory'),
 ('oracle_privileges','Backend/scripts/rc2c_oracle_privilege_audit.py','Review inherited and direct privileges'),
 ('oracle_concurrency','Backend/scripts/rc2c_oracle_grade_rollback_race.py','Disposable transaction rehearsal'),
 ('oracle_restore','scripts/rc2d_backup_readiness.py','Checksum only; actual disposable restore separately required'),
 ('redis_auth','scripts/test_rc2c_auth_redis_native.py','Isolated Redis authentication'),
 ('redis_judge','scripts/test_rc2a_redis_native.py','Isolated Redis judge capacity'),
 ('docker_judge','scripts/test_rc2_native_gate.py','Native judge regression'),
 ('browser','scripts/test_rc1_browser_native.py','Browser acceptance; expand RC3 workflows'),
 ('dependencies','scripts/rc2c_dependency_audit.py','Network approval required; container audit separate'),
 ('live_roles','scripts/test_rc2c_live_roles.py','Live role checks; cross-object cases separately required'),
 ('paired_account_reads','scripts/test_rc3g1_cross_account_native.py','Synthetic staging paired account controls; no writes'),
 ('practice_recovery','scripts/test_rc3c_lab_native.py','Disposable practice worker'),
 ('grade_quality','scripts/test_rc3d_quality_native.py','Native grade-quality checks'),
)
def native_plan(root=ROOT):
    return [{'gate':name,'script':path,'purpose':purpose,'status':'NOT_RUN','script_present':(Path(root)/path).is_file()} for name,path,purpose in NATIVE_GATES]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
    if a.report.exists():p.error('Fresh report path required.')
    data=source_audit();data['native_gates']=native_plan();data['native_acceptance']='NOT_RUN'
    with a.report.open('x',encoding='utf8') as f:json.dump(data,f,indent=2)
    print(data['status']);return int(data['status']!='PASS_SOURCE_AUDIT' or not all(x['script_present'] for x in data['native_gates']))
if __name__=='__main__':sys.exit(main())
