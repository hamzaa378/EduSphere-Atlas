import importlib.util,sys,types,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from core.rc3g2_database import source_plan,grant_contract,grant_drift,fk_index_coverage,compare_counts
from core.rc3g_schema import baseline_tables,TABLES
ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
class ContractTests(unittest.TestCase):
    def test_real_source(self):
        p=source_plan(ROOT);self.assertEqual([s['expected_table_count_after'] for s in p['steps']],[78,79,80,82]);self.assertEqual(len(p['candidate_objects']),10);self.assertFalse(p['activation_approved'])
    def test_grants(self):
        o,c=grant_contract('GRANT SELECT, INSERT ON T TO EDUSPHERE_APP;\nGRANT UPDATE (A, B)\n ON T TO EDUSPHERE_APP;');self.assertEqual(o,{('T','SELECT'),('T','INSERT')});self.assertEqual(c,{('T','A','UPDATE'),('T','B','UPDATE')})
    def test_unexpected_grantee(self):
        with self.assertRaises(ValueError):grant_contract('GRANT SELECT ON T TO PUBLIC;')
    def test_unknown_privilege(self):
        with self.assertRaises(ValueError):grant_contract('GRANT ALL ON T TO EDUSPHERE_APP;')
    def test_exact(self):self.assertEqual(grant_drift(({('T','SELECT')},set()),[('EDUSPHERE_APP','T','SELECT','NO')],[])['status'],'MATCH_SOURCE_DIRECT_GRANTS')
    def test_grant_drift(self):
        r=grant_drift(({('T','SELECT')},{('T','C','UPDATE')}),[('EDUSPHERE_APP','T','DELETE','YES'),('PUBLIC','T','SELECT','NO')],[('EDUSPHERE_APP','T','X','UPDATE','NO')]);self.assertEqual(r['status'],'REVIEW');self.assertEqual(r['missing_object_grants'],[('T','SELECT')]);self.assertEqual(len(r['delegable_grants']),1);self.assertEqual(len(r['other_grantees_review']),1);self.assertEqual(r['missing_column_grants'],[('T','C','UPDATE')]);self.assertEqual(r['unexpected_column_grants'],[('T','X','UPDATE')])
    def test_index_prefix(self):
        r=fk_index_coverage([('T','FK',['A','B'])],[('T','I',['B','A','C'],'VALID','VISIBLE','NORMAL','NO')]);self.assertEqual(r[0]['covering_indexes'],['I'])
    def test_index_wrong_prefix(self):self.assertEqual(fk_index_coverage([('T','FK',['A'])],[('T','I',['B','A'],'VALID','VISIBLE','NORMAL','NO')])[0]['status'],'REVIEW_INDEX')
    def test_index_exclusions(self):
        for meta in [('UNUSABLE','VISIBLE','NORMAL','NO'),('VALID','INVISIBLE','NORMAL','NO'),('VALID','VISIBLE','BITMAP','NO'),('VALID','VISIBLE','NORMAL','YES')]:
            self.assertEqual(fk_index_coverage([('T','FK',['A'])],[('T','I',['A'],*meta)])[0]['status'],'REVIEW_INDEX')
    def test_counts(self):
        b=dict.fromkeys(baseline_tables(),1);a={**b,**dict.fromkeys(TABLES,0)};self.assertEqual(compare_counts(b,a)['status'],'MATCH_COUNTS_ONLY');a[next(iter(TABLES))]=1;self.assertEqual(compare_counts(b,a)['status'],'REVIEW')
    def test_changed_original(self):
        b=dict.fromkeys(baseline_tables(),1);a={**b,**dict.fromkeys(TABLES,0)};a[next(iter(b))]=2;self.assertEqual(len(compare_counts(b,a)['changed_baseline_tables']),1)
    def test_bad_counts(self):
        b=dict.fromkeys(baseline_tables(),1);a={**b,**dict.fromkeys(TABLES,0)};a[next(iter(b))]=True
        with self.assertRaises(ValueError):compare_counts(b,a)
class NativeToolTests(unittest.TestCase):
    def setUp(self):self.audit=load('rc3g2_audit',ROOT/'Backend/scripts/rc3g2_db_audit.py');self.bench=load('rc3g2_bench',ROOT/'Backend/scripts/rc3g2_read_benchmark.py')
    def test_identity(self):
        c=Mock();c.fetchall.return_value=[('WRONG','XEPDB1')]
        with self.assertRaises(ValueError):self.audit.audit(c,'owner')
        self.assertEqual(c.execute.call_count,1)
    def test_app_session(self):
        c=Mock();c.fetchall.side_effect=[[('EDUSPHERE_APP','XEPDB1')],[('CREATE SESSION',)],[]];self.assertEqual(self.audit.audit(c,'app')['status'],'SESSION_BASELINE_MATCH')
    def test_app_roles(self):
        c=Mock();c.fetchall.side_effect=[[('EDUSPHERE_APP','XEPDB1')],[('CREATE SESSION',)],[('DBA',)]];self.assertEqual(self.audit.audit(c,'app')['status'],'REVIEW')
    def test_owner_metadata(self):
        c=Mock();p=source_plan(ROOT);o,k=grant_contract((ROOT/'Database/install.sql').read_text());c.fetchall.side_effect=[[('EDUSPHERE_OWNER','XEPDB1')],[(x,) for x in p['baseline_tables']],[],[],[],[],[('EDUSPHERE_APP',*x,'NO') for x in o],[('EDUSPHERE_APP',*x,'NO') for x in k],[('T','FK','A')],[('T','I','A','VALID','VISIBLE','NORMAL','NO')]];r=self.audit.audit(c,'owner');self.assertEqual(r['status'],'BASELINE_METADATA_MATCH');self.assertEqual(r['index_review_count'],0)
    def test_benchmark(self):
        c=Mock();c.fetchone.return_value=(10,);r=self.bench.measure(c,dict.fromkeys(self.bench.QUERIES,5),2);self.assertEqual(c.execute.call_count,6);self.assertTrue(all(x['nonempty_control'] for x in r.values()))
    def test_empty_control(self):
        c=Mock();c.fetchone.return_value=(0,);r=self.bench.measure(c,dict.fromkeys(self.bench.QUERIES,5),1);self.assertFalse(any(x['nonempty_control'] for x in r.values()))
    def test_bound(self):
        c=Mock()
        with self.assertRaises(ValueError):self.bench.measure(c,dict.fromkeys(self.bench.QUERIES,5),21)
        c.execute.assert_not_called()
class CancellationTests(unittest.TestCase):
    def setUp(self):
        fake=types.ModuleType('pyodbc');fake.Error=type('DriverError',(Exception,),{});fake.connect=Mock()
        with patch.dict(sys.modules,{'pyodbc':fake}):self.m=load('database.rc3g2_connection',ROOT/'Backend/database/connection.py')
        self.c=Mock();self.m._CONNECTION_STATE.conn=self.c
    def test_interrupt_rollback(self):
        with self.assertRaises(KeyboardInterrupt):
            with self.m.oracle_transaction():raise KeyboardInterrupt()
        self.c.rollback.assert_called_once();self.c.commit.assert_not_called()
    def test_standalone_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            with self.m.oracle_connection(commit=True):raise KeyboardInterrupt()
        self.c.rollback.assert_called_once();self.c.commit.assert_not_called()
    def test_caught_nested_interrupt(self):
        with self.assertRaises(self.m.DatabaseError):
            with self.m.oracle_transaction():
                try:
                    with self.m.oracle_transaction():raise KeyboardInterrupt()
                except KeyboardInterrupt:pass
        self.c.commit.assert_not_called();self.c.rollback.assert_called_once()
