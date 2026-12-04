import io,os,struct,sys,unittest,zipfile,types,importlib.util
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch,Mock,PropertyMock
from core.operational_metrics import Metrics,OperationalMetricsMiddleware
from core.rc3g_schema import inspect_inventory,TABLES,FLAGS,SEQUENCES,CANDIDATES,baseline_tables
from assignments.upload_policy import inspect_upload
from core.exceptions import ValidationError

class MetricsTests(unittest.TestCase):
    def test_buckets(self):
        m=Metrics()
        for seconds in (.01,.011,.05,.1,.25,.5,1,5,5.001):m.start();m.finish('GET',200,seconds)
        d=m.snapshot();self.assertEqual(d['requests_completed'],9);self.assertEqual(d['latency_ms'],{'10':1,'50':2,'100':1,'250':1,'500':1,'1000':1,'5000':1,'overflow':1})
    def test_unknown_methods_bounded(self):
        m=Metrics()
        for i in range(100):m.start();m.finish(str(i),999,0)
        self.assertEqual(m.snapshot()['responses'],[{'method':'OTHER','status_family':'other','count':100}])
    def test_concurrent_aggregation(self):
        m=Metrics()
        def work(i):
            for _ in range(500):m.start();m.finish('GET',200,.02)
        with ThreadPoolExecutor(max_workers=8) as ex:list(ex.map(work,range(8)))
        self.assertEqual(m.snapshot()['requests_completed'],4000);self.assertEqual(m.snapshot()['in_flight'],0)
    def test_peak(self):
        m=Metrics();m.start();m.start();m.finish('POST',400,0);self.assertEqual(m.snapshot()['peak_in_flight'],2);self.assertEqual(m.snapshot()['in_flight'],1)
    def test_middleware_no_request_metadata(self):
        m=Metrics();request=SimpleNamespace(path_info='/api/private/123',method='POST',body=b'secret')
        with patch('core.operational_metrics.metrics',m):OperationalMetricsMiddleware(lambda r:SimpleNamespace(status_code=201))(request)
        self.assertNotIn('private',str(m.snapshot()));self.assertNotIn('secret',str(m.snapshot()));self.assertEqual(m.snapshot()['responses'][0]['status_family'],'2xx')
    def test_middleware_exception(self):
        m=Metrics()
        with patch('core.operational_metrics.metrics',m):
            with self.assertRaises(RuntimeError):OperationalMetricsMiddleware(lambda r:(_ for _ in ()).throw(RuntimeError()))(SimpleNamespace(path_info='/api/x',method='GET'))
        self.assertEqual(m.snapshot()['in_flight'],0);self.assertEqual(m.snapshot()['responses'][0]['status_family'],'5xx')
    def test_non_api(self):
        m=Metrics()
        with patch('core.operational_metrics.metrics',m):OperationalMetricsMiddleware(lambda r:None)(SimpleNamespace(path_info='/static/x',method='GET'))
        self.assertEqual(m.snapshot()['requests_completed'],0)

class SchemaTests(unittest.TestCase):
    base={f'BASE_{i}' for i in range(76)}
    def test_actual_baseline_size(self):self.assertEqual(len(baseline_tables()),76)
    def test_contract(self):self.assertEqual((len(TABLES),len(SEQUENCES),len(FLAGS),len(CANDIDATES)),(6,2,5,4))
    def test_baseline(self):self.assertTrue(inspect_inventory(self.base,self.base,{})['safe_baseline'])
    def test_active_flags_block(self):
        for f in FLAGS:self.assertFalse(inspect_inventory(self.base,self.base,{f:True})['safe_baseline'])
    def test_partial(self):self.assertEqual(inspect_inventory(self.base,self.base|{next(iter(TABLES))},{})['state'],'PARTIAL_CANDIDATE_INVENTORY')
    def test_full_is_not_activation(self):
        r=inspect_inventory(self.base,self.base|TABLES,{});self.assertEqual(r['visible_count'],82);self.assertFalse(r['activation_approved']);self.assertFalse(r['safe_baseline'])
    def test_unexpected_table(self):self.assertEqual(inspect_inventory(self.base,self.base|{'UNKNOWN'}, {})['state'],'INVENTORY_MISMATCH')
    def test_missing_table(self):self.assertEqual(inspect_inventory(self.base,set(list(self.base)[1:]),{})['state'],'INVENTORY_MISMATCH')
    def test_wrong_baseline_size(self):self.assertFalse(inspect_inventory({'X'},{'X'}, {})['safe_baseline'])

class UploadIntegrityTests(unittest.TestCase):
    def fixture(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',compression=zipfile.ZIP_STORED) as z:z.writestr('test.txt',b'hello')
        return b.getvalue()
    def test_clean_archive(self):inspect_upload('.zip',self.fixture())
    def test_corrupt_crc(self):
        b=bytearray(self.fixture());offset=30+struct.unpack_from('<H',b,26)[0]+struct.unpack_from('<H',b,28)[0];b[offset]^=1
        with patch('assignments.upload_policy.security_event') as e:
            with self.assertRaises(ValidationError):inspect_upload('.zip',bytes(b))
            e.assert_called_once_with('upload_rejected')
    def test_bad_compressed_stream(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',compression=zipfile.ZIP_DEFLATED) as z:z.writestr('test.txt',b'hello')
        raw=bytearray(b.getvalue());raw[38]=255
        with patch('assignments.upload_policy.security_event'):
            with self.assertRaises(ValidationError):inspect_upload('.zip',bytes(raw))
    def test_path_traversal(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('../test.txt','abc')
        with patch('assignments.upload_policy.security_event'):
            with self.assertRaises(ValidationError):inspect_upload('.zip',b.getvalue())

class TimeoutTests(unittest.TestCase):
    def setUp(self):
        fake=types.ModuleType('pyodbc');fake.Error=type('DriverError',(Exception,),{});fake.connect=Mock()
        spec=importlib.util.spec_from_file_location('database.rc3g_timeout_test',Path(__file__).resolve().parents[1]/'database/connection.py')
        self.module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'pyodbc':fake}):spec.loader.exec_module(self.module)
        self.driver=fake;self.conn=Mock();fake.connect.return_value=self.conn
    def test_configured_timeout(self):
        with patch.dict(os.environ,{'RC3G_ODBC_STATEMENT_TIMEOUT_SECONDS':'30','ODBC_CONNECTION_STRING':'fixture'}):self.assertIs(self.module._new_connection(),self.conn)
        self.assertEqual(self.conn.timeout,30)
    def test_default_untouched(self):
        with patch.dict(os.environ,{'RC3G_ODBC_STATEMENT_TIMEOUT_SECONDS':'0','ODBC_CONNECTION_STRING':'fixture'}):self.module._new_connection()
        self.assertNotIn('timeout',vars(self.conn))
    def test_invalid_never_connects(self):
        with patch.dict(os.environ,{'RC3G_ODBC_STATEMENT_TIMEOUT_SECONDS':'601'}):
            with self.assertRaises(ValueError):self.module._new_connection()
        self.driver.connect.assert_not_called()
    def test_driver_failure_closes_handle(self):
        with patch.dict(os.environ,{'RC3G_ODBC_STATEMENT_TIMEOUT_SECONDS':'10','ODBC_CONNECTION_STRING':'fixture'}),patch.object(type(self.conn),'timeout',new_callable=PropertyMock,create=True) as prop:
            prop.side_effect=RuntimeError('not supported')
            with self.assertRaises(RuntimeError):self.module._new_connection()
        self.conn.close.assert_called_once();self.assertEqual(self.module.connection_statistics()['opened'],0)

if __name__=='__main__':unittest.main()
