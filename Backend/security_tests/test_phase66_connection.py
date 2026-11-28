"""Simulated driver tests. No Oracle connection or credentials."""
import importlib.util,sys,types,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from core.exceptions import DatabaseError,BusinessRuleError
class DriverError(Exception):pass
class Connections(unittest.TestCase):
 def setUp(self):
  fake=types.ModuleType('pyodbc');fake.Error=DriverError;fake.connect=Mock()
  spec=importlib.util.spec_from_file_location('phase66_conn_test',Path(__file__).resolve().parents[1]/'database/connection.py')
  self.m=importlib.util.module_from_spec(spec)
  with patch.dict(sys.modules,{'pyodbc':fake}):spec.loader.exec_module(self.m)
  self.conn=Mock();self.m._CONNECTION_STATE.conn=self.conn
 def test_commit_once(self):
  with self.m.oracle_transaction():
   with self.m.oracle_transaction():pass
  self.conn.commit.assert_called_once();self.conn.rollback.assert_not_called()
 def test_business_failure(self):
  with self.assertRaises(BusinessRuleError):
   with self.m.oracle_transaction():raise BusinessRuleError('invalid')
  self.conn.rollback.assert_called_once();self.conn.commit.assert_not_called()
 def test_rollback_failure_discards(self):
  self.conn.rollback.side_effect=DriverError('private')
  with self.assertRaises(BusinessRuleError):
   with self.m.oracle_transaction():raise BusinessRuleError('invalid')
  self.assertIsNone(self.m._CONNECTION_STATE.conn);self.conn.close.assert_called_once()
 def test_commit_failure(self):
  self.conn.commit.side_effect=DriverError('ORA-03113')
  with self.assertRaises(DatabaseError):
   with self.m.oracle_transaction():pass
  self.assertIsNone(self.m._CONNECTION_STATE.conn);self.conn.commit.assert_called_once()
 def test_failed_close_does_not_mask(self):
  self.conn.close.side_effect=DriverError('secret');self.m.close_thread_connection();self.assertIsNone(self.m._CONNECTION_STATE.conn)
 def test_read_cleanup_discards(self):
  self.conn.rollback.side_effect=DriverError('secret')
  with self.m.oracle_request_scope():pass
  self.assertIsNone(self.m._CONNECTION_STATE.conn)
 def test_nested_caught_failure_rolls_back(self):
  with self.assertRaises(DatabaseError):
   with self.m.oracle_transaction():
    try:
     with self.m.oracle_transaction():raise BusinessRuleError('invalid')
    except BusinessRuleError:pass
  self.conn.commit.assert_not_called();self.conn.rollback.assert_called_once()
 def test_connect_failure(self):
  self.m._CONNECTION_STATE.conn=None
  with patch.object(self.m,'_get_connection',side_effect=DriverError('ORA-12541')):
   with self.assertRaises(DatabaseError):
    with self.m.oracle_transaction():pass
