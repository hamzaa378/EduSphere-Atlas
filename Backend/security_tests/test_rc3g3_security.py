import ast,sqlite3,sys,tempfile,unittest,importlib.util
from pathlib import Path
from unittest.mock import Mock,patch
from contextlib import contextmanager
from accounts.recovery_policy import snapshot,unchanged,validate_replacement
from core.rc3g3_incidents import refresh,summary,transition,MAX_CASES
from core.rc3g3_infrastructure import redis_configuration,redis_probe
ROOT=Path(__file__).resolve().parents[2]
USER={'user_id':5,'role':'STUDENT','account_status':'ACTIVE','password_hash':'old-hash','username':'student'}

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def function(file,name,env):
    node=next(x for x in ast.parse((ROOT/file).read_text()).body if isinstance(x,ast.FunctionDef) and x.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),file,'exec'),env);return env[name]

class Recovery(unittest.TestCase):
    def test_valid(self):self.assertEqual(snapshot(USER),(5,'STUDENT','old-hash'))
    def test_invalid_account(self):
        for fields in ({'account_status':'LOCKED'},{'role':'UNKNOWN'},{'user_id':True},{'password_hash':''}):
            with self.subTest(fields=fields),self.assertRaises(ValueError):snapshot({**USER,**fields})
    def test_stale_snapshot(self):
        for fields in ({'password_hash':'new'},{'role':'ADMIN'},{'account_status':'DISABLED'},{'user_id':6}):self.assertFalse(unchanged(snapshot(USER),{**USER,**fields}))
        self.assertTrue(unchanged(snapshot(USER),USER))
    def test_password(self):
        p='long replacement secret';self.assertEqual(validate_replacement(p,p,'student'),p)
        for a,b,u in [('short','short','student'),(p,p+'x','student'),(p,p,p.upper()),(' '*20,' '*20,'student')]:
            with self.assertRaises(ValueError):validate_replacement(a,b,u)
    def test_confirmation_before_lookup(self):
        t=(ROOT/'Backend/accounts/management/commands/set_lms_password.py').read_text();self.assertLess(t.index("if not options['confirm_identity_verified']"),t.index('user=get_user_by_username'));self.assertIn('expected=expected',t)
    def test_mfa_candidate_guard(self):
        t=(ROOT/'Backend/accounts/management/commands/prepare_admin_mfa.py').read_text();self.assertIn("options['confirm_admin_recovery']",t);self.assertIn('os.O_EXCL',t);self.assertIn('0o600',t);self.assertIn('unchanged(snapshot(user)',t)

class Incidents(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.now=200*3600
        self.db.execute('CREATE TABLE security_hourly(hour INT,event TEXT,count INT,PRIMARY KEY(hour,event))')
    def add(self,event,count,hour=200):self.db.execute('INSERT OR REPLACE INTO security_hourly VALUES(?,?,?)',(hour,event,count))
    def test_thresholds(self):
        self.add('auth_limited',49);self.add('mfa_rejected',10);self.add('unknown',9999);refresh(self.db,self.now);r=summary(self.db);self.assertEqual(r['counts']['OPEN'],1);self.assertEqual(r['items'][0]['event'],'mfa_rejected')
    def test_idempotent_peak(self):
        self.add('auth_limited',50);refresh(self.db,self.now);a=summary(self.db)['items'][0];self.add('auth_limited',70);refresh(self.db,self.now+10);b=summary(self.db)['items'][0];self.assertEqual(a['id'],b['id']);self.assertEqual(b['peak_count'],70)
    def test_lifecycle(self):
        self.add('shared_auth_unavailable',1);refresh(self.db,self.now);i=summary(self.db)['items'][0]['id']
        with self.assertRaises(ValueError):transition(self.db,i,'close',self.now)
        transition(self.db,i,'acknowledge',self.now);transition(self.db,i,'close',self.now);refresh(self.db,self.now);self.assertEqual(summary(self.db)['counts']['CLOSED'],1)
        with self.assertRaises(ValueError):transition(self.db,i,'acknowledge',self.now)
    def test_stale_hour(self):
        self.add('shared_auth_unavailable',1,32);refresh(self.db,self.now);self.assertEqual(summary(self.db)['items'],[])
    def test_capacity(self):
        from uuid import uuid4
        refresh(self.db,self.now);self.db.executemany('INSERT INTO security_review VALUES(?,?,?,?,?,?)',[(str(uuid4()),i,'x',1,'OPEN',self.now) for i in range(MAX_CASES)]);self.add('mfa_rejected',10);refresh(self.db,self.now);r=summary(self.db);self.assertTrue(r['capacity_reached']);self.assertTrue(r['truncated']);self.assertEqual(r['counts']['OPEN'],MAX_CASES)
    def test_retention(self):
        from uuid import uuid4
        refresh(self.db,self.now);self.db.execute('INSERT INTO security_review VALUES(?,?,?,?,?,?)',(str(uuid4()),0,'x',1,'CLOSED',0));refresh(self.db,91*86400);self.assertEqual(summary(self.db)['items'],[])
    def test_invalid_id(self):
        with self.assertRaises(ValueError):transition(self.db,'not-a-uuid','close',self.now)
    def test_durable_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.sqlite3';db=sqlite3.connect(path);db.execute('CREATE TABLE security_hourly(hour INT,event TEXT,count INT)');db.execute("INSERT INTO security_hourly VALUES(200,'upload_rejected',21)");refresh(db,self.now);db.commit();db.close();db=sqlite3.connect(path)
            self.assertEqual(summary(db)['counts']['OPEN'],1);db.close()

class Infrastructure(unittest.TestCase):
    def test_config(self):
        self.assertEqual(redis_configuration('')['state'],'disabled');self.assertEqual(redis_configuration('redis://:secret@localhost:6379/0')['state'],'configured');self.assertEqual(redis_configuration('rediss://:secret@redis.example/0')['state'],'configured')
        for url in ('redis://:secret@remote.example/0','redis://localhost','rediss://:secret@remote/0?ssl_cert_reqs=none','https://remote','redis://localhost:bad'):self.assertEqual(redis_configuration(url)['state'],'review')
        self.assertNotIn('secret',str(redis_configuration('rediss://:secret@remote/0')))
    def test_metadata(self):
        c=Mock();c.ping.return_value=True;c.info.side_effect=[{'maxmemory_policy':'noeviction'},{'aof_enabled':1,'aof_last_write_status':'ok'},{'role':'master'}];self.assertEqual(redis_probe(c)['status'],'metadata_match');self.assertEqual(c.info.call_count,3)
    def test_unsafe_metadata(self):
        c=Mock();c.ping.return_value=True;c.info.side_effect=[{'maxmemory_policy':'allkeys-lru'},{'aof_enabled':0},{'role':'slave'}];self.assertEqual(redis_probe(c)['status'],'review')
    def test_unavailable(self):
        c=Mock();c.ping.side_effect=OSError('private details');self.assertEqual(redis_probe(c),{'status':'unavailable'});c.info.assert_not_called()
    def test_acl(self):
        c=Mock();c.ping.return_value=True;c.info.side_effect=OSError('private');self.assertEqual(redis_probe(c),{'status':'metadata_unavailable','ping':True})
    def test_benchmark_control(self):
        m=load('bench','scripts/rc3g3_http_benchmark.py');c=Mock(return_value=('failed',2));self.assertEqual(m.benchmark(8002,'v',10,2,c)['status'],'CONTROL_FAILED');c.assert_called_once()
    def test_benchmark_success(self):
        m=load('bench','scripts/rc3g3_http_benchmark.py');c=Mock(return_value=('ok',3));r=m.benchmark(8002,'v',20,4,c);self.assertEqual(r['status'],'PASS_HEALTH_ONLY');self.assertEqual(r['p95_ms'],3);self.assertEqual(c.call_count,21)
    def test_benchmark_bounds(self):
        m=load('bench','scripts/rc3g3_http_benchmark.py');c=Mock()
        for args in ((80,10,1),(8002,201,2),(8002,10,9),(8002,2,4)):
            with self.assertRaises(ValueError):m.benchmark(args[0],'v',args[1],args[2],c)
        c.assert_not_called()
    def test_container_no_tools(self):
        m=load('audit','scripts/rc3g3_container_audit.py')
        with patch.object(m.shutil,'which',return_value=None):self.assertEqual(m.scan('edusphere-quiz-judge:test')['status'],'TOOL_NOT_INSTALLED')
        with self.assertRaises(ValueError):m.scan('arbitrary:latest')
    def test_container_bound_identity(self):
        m=load('audit','scripts/rc3g3_container_audit.py');digest='sha256:'+'a'*64
        import json
        with patch.object(m.shutil,'which',return_value='tool'),patch.object(m.subprocess,'run',side_effect=[Mock(stdout=digest),Mock(returncode=0,stdout=json.dumps({'Metadata':{'ImageID':'wrong'},'Results':[{}]}))]):self.assertEqual(m.scan('edusphere-quiz-judge:test')['status'],'INCOMPLETE')
    def test_container_report(self):
        m=load('audit','scripts/rc3g3_container_audit.py');digest='sha256:'+'a'*64
        import json
        with patch.object(m.shutil,'which',return_value='tool'),patch.object(m.subprocess,'run',side_effect=[Mock(stdout=digest),Mock(returncode=0,stdout=json.dumps({'Metadata':{'ImageID':digest},'Results':[{'Vulnerabilities':[{'Severity':'HIGH'}]}]}))]) as run:
            self.assertEqual(m.scan('edusphere-quiz-judge:test')['counts'],{'HIGH':1});self.assertIn(digest,run.call_args.args[0]);self.assertIn('docker',run.call_args.args[0])
    def test_queue_maintenance(self):
        db=sqlite3.connect(':memory:');self.addCleanup(db.close);db.execute('CREATE TABLE lab_job(state TEXT,payload TEXT,reason TEXT,updated INT,created INT,lease TEXT,expires INT)');db.execute("INSERT INTO lab_job VALUES('RUNNING',NULL,NULL,0,0,'token',9)")
        @contextmanager
        def conn():yield db
        env={'connection':conn,'time':Mock(time=lambda:10),'TERMINAL':('COMPLETED','FAILED','CANCELLED','EXPIRED'),'QUEUE_SECONDS':900,'RETENTION_SECONDS':86400};env['cleanup']=function('Backend/quiz/lab_queue.py','cleanup',env);r=function('Backend/quiz/lab_queue.py','maintenance',env)();self.assertEqual(r['uncertain'],1);self.assertEqual(r['counts']['FAILED'],1);self.assertIsNone(db.execute('SELECT lease FROM lab_job').fetchone()[0])

class RecoveryTransaction(unittest.TestCase):
    def check(self,current,valid):
        import types
        from accounts import recovery_policy
        from core import security_events
        db=types.ModuleType('database.connection');sessions=types.ModuleType('accounts.auth_sessions')
        order=[]
        @contextmanager
        def transaction():
            order.append('begin')
            try:yield
            except BaseException:order.append('rollback');raise
            else:order.append('commit')
        db.oracle_transaction=transaction;sessions.SessionRejected=type('SessionRejected',(Exception,),{});sessions.lock_account=lambda _:order.append('lock') or current;sessions._revoke_all_locked=lambda _:order.append('revoke')
        env={'__name__':'accounts.repository','__package__':'accounts','object_name':lambda t:t,'execute':lambda *args:order.append('write')}
        fn=function('Backend/accounts/repository.py','set_password_hash',env)
        with patch.dict(sys.modules,{'database.connection':db,'accounts.auth_sessions':sessions}),patch.object(security_events,'security_event',lambda _:order.append('event')):
            if valid:fn(5,'replacement',expected=snapshot(USER));self.assertEqual(order,['begin','lock','write','revoke','commit','event'])
            else:
                with self.assertRaises(sessions.SessionRejected):fn(5,'replacement',expected=snapshot(USER))
                self.assertEqual(order,['begin','lock','rollback'])
    def test_lock_then_revoke(self):self.check(USER,True)
    def test_race_no_write(self):self.check({**USER,'password_hash':'changed'},False)

class Scanner(unittest.TestCase):
    def test_slot_exhaustion(self):
        import types,threading
        from core.exceptions import BusinessRuleError,ValidationError
        from core import security_events
        django=types.ModuleType('django');conf=types.ModuleType('django.conf');conf.settings=types.SimpleNamespace(configured=True,RC2D_UPLOAD_SCANNER='/fake/scanner',RC2D_UPLOAD_SCAN_REQUIRED=True)
        with patch.dict(sys.modules,{'django':django,'django.conf':conf}):m=load('quarantine','Backend/assignments/quarantine.py')
        m._scan_slots.acquire();m._scan_slots.acquire()
        with patch.object(m,'security_event') as event:
            with self.assertRaises(BusinessRuleError):m.scan_before_storage(b'data')
            event.assert_called_once_with('upload_rejected')
        m._scan_slots.release();m._scan_slots.release()
        with patch.object(m,'security_event'):
            for _ in range(3):
                with self.assertRaises(BusinessRuleError):m.scan_before_storage(b'data')
        # A failed scan must release its slot.
        self.assertTrue(m._scan_slots.acquire(blocking=False));self.assertTrue(m._scan_slots.acquire(blocking=False));m._scan_slots.release();m._scan_slots.release()
