"""Verify an already compiled RC1 release and resume only its native judge gate.
Explicit archive SHA/counts are pinned by the consolidated release instructions.
No reinstall, source extraction, frontend rebuild, database changes, or feature activation.
Use the existing project's virtualenv Python. Prior evidence is never modified.
"""
import argparse,hashlib,json,re,sys,zipfile
from pathlib import Path,PurePosixPath
from test_rc1_native_gate import run_gate
ROOT=Path(__file__).resolve().parents[1]

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def safe(root,name):
    if not isinstance(name,str) or not name or '\\' in name or ':' in name or any(p in ('','.','..') for p in name.split('/')) or PurePosixPath(name).is_absolute():raise ValueError('Unsafe inventory path')
    root=root.resolve();path=root/name
    # Reject links in any component (including junctions resolving outside root).
    if not path.is_file() or path.resolve()!=path or not path.resolve().is_relative_to(root):raise ValueError('Missing or unsafe inventory member: '+name)
    return path

def read_log(path):
    raw=path.read_bytes()
    return raw.decode('utf-16') if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else raw.decode('utf-8-sig')

def verify(archive,expected_sha,project,evidence,expected_source,backend,frontend,vue):
    if not re.fullmatch('[0-9a-f]{64}',expected_sha) or sha(archive)!=expected_sha:raise ValueError('Release archive checksum mismatch.')
    with zipfile.ZipFile(archive) as z:
        entries=[i.filename for i in z.infolist() if not i.is_dir()]
        if len(entries)!=len(set(n.casefold() for n in entries)):raise ValueError('Duplicate archive paths.')
        root='EduSphere-Atlas/';manifest_name=root+'SOURCE_SHA256.txt'
        manifest=z.read(manifest_name)
        if safe(project,'SOURCE_SHA256.txt').read_bytes()!=manifest:raise ValueError('Source manifest differs from pinned archive.')
        listed={}
        for line in manifest.decode('utf-8-sig').splitlines():
            m=re.fullmatch(r'([0-9a-f]{64})  (.+)',line)
            if not m:raise ValueError('Malformed source manifest.')
            digest,name=m.groups()
            if name.casefold() in listed:raise ValueError('Duplicate source path.')
            listed[name.casefold()]=name
            if sha(safe(project,name))!=digest or hashlib.sha256(z.read(root+name)).hexdigest()!=digest:raise ValueError('Source mismatch: '+name)
        if len(listed)!=expected_source or set(entries)!={manifest_name,*[root+n for n in listed.values()]}:raise ValueError('Unexpected manifest coverage.')
    checks={'00_source.log':f'PASS: ZIP SHA256; {expected_source} source hashes','03_installer_structure.log':'Ran 6 tests','03_backend.log':f'Backend executions: {backend} failed groups: []','03_vue.log':f'PASS: {vue} Vue SFCs','04_vite_build.log':'built in','05_django_check.log':'System check identified no issues','05_oracle_app_readonly.log':'PASS: PHASE50_APP_ACCOUNT_READ_ONLY','05_judge_configuration.log':'PASS: all three verified profiles configured'}
    for name,marker in checks.items():
        if marker not in read_log(safe(evidence,name)):raise ValueError('Missing prior gate evidence: '+name)
    tap=read_log(safe(evidence,'03_frontend.log'))
    for count in (f'tests {frontend}',f'pass {frontend}','fail 0','cancelled 0','skipped 0','todo 0'):
        if len(re.findall(r'^# '+re.escape(count)+r'\s*$',tap,re.M))!=1:raise ValueError('Missing or ambiguous TAP count: '+count)
    dist=(project/'Frontend'/'dist').resolve()
    inventory=json.loads(read_log(safe(evidence,'04_dist_inventory.json')))
    if not isinstance(inventory,list) or not inventory:raise ValueError('Production inventory must be a nonempty array.')
    seen=set();snapshot={}
    for item in inventory:
        if not isinstance(item,dict) or set(item)!={'path','sha256','bytes'} or not isinstance(item['path'],str) or not isinstance(item['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',item['sha256']) or type(item['bytes']) is not int or item['bytes']<0:raise ValueError('Invalid production entry.')
        name=item['path'];key=name.casefold()
        if key in seen:raise ValueError('Duplicate production entry.')
        seen.add(key);file=safe(dist,name)
        if file.stat().st_size!=item['bytes'] or sha(file)!=item['sha256']:raise ValueError('Production asset mismatch: '+name)
        snapshot[name]=item['sha256']
    actual={p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file()}
    if set(snapshot)!=actual or 'index.html' not in snapshot:raise ValueError('Production inventory coverage mismatch.')
    return {'source_files':expected_source,'backend_executions':backend,'frontend_tests':frontend,'vue_components':vue,'production_files':len(snapshot),'assets':snapshot}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('archive','prior-evidence','report-directory','baseline-env'):p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--expected-sha',required=True)
    for field in ('source-count','backend-count','frontend-count','vue-count'):p.add_argument('--'+field,type=int,required=True)
    p.add_argument('--node',default='node');p.add_argument('--verify-only',action='store_true');p.add_argument('--rc2',action='store_true');a=p.parse_args()
    if a.report_directory.exists():p.error('Fresh report directory required.')
    new_env=ROOT/'Backend'/'.env';old_env=a.baseline_env.resolve()
    if old_env==new_env.resolve() or not old_env.is_file() or not new_env.is_file() or sha(old_env)!=sha(new_env):p.error('Current and separate protected baseline configurations must match; inspect locally, do not overwrite.')
    env_digest=sha(old_env)
    args=(a.archive.resolve(),a.expected_sha,ROOT,a.prior_evidence.resolve(),a.source_count,a.backend_count,a.frontend_count,a.vue_count)
    before=verify(*args)
    print(f"PASS: {before['source_files']} source hashes and {before['production_files']} compiled assets; prior portable gate evidence matched.")
    if a.verify_only:
        a.report_directory.mkdir(parents=True,exist_ok=False)
        (a.report_directory/'summary.json').write_text(json.dumps({**before,'status':'PASS_VERIFY_ONLY_NATIVE_NOT_RUN'},indent=2),encoding='utf-8');return 0
    if a.rc2:
        for filename,marker in [('03_recovery_tests.log','Ran 8 tests'),('03_activation_tests.log','Ran 6 tests')]:
            if marker not in read_log(safe(a.prior_evidence,filename)):raise ValueError('Missing RC2 gate evidence: '+filename)
        from test_rc2_native_gate import run_gate as rc2_gate
        summary=rc2_gate(a.report_directory.resolve(),a.node)
    else:summary=run_gate(a.report_directory.resolve(),a.node)
    after=verify(*args)
    if before!=after or sha(old_env)!=env_digest or sha(new_env)!=env_digest:raise RuntimeError('Source, assets or private configuration changed during native recovery.')
    (a.report_directory/'recovery_summary.json').write_text(json.dumps({**summary,**{k:v for k,v in after.items() if k!='assets'},'status':'PASS_NATIVE_RECOVERY','prior_portable_results_reused':True,'private_config_unchanged':True},indent=2),encoding='utf-8')
    print('PASS: RC1 native recovery; live UI, Redis and Oracle concurrency remain separate gates.');return 0
if __name__=='__main__':sys.exit(main())
