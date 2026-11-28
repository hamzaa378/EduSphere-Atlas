import re,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Backend'))
from administration.phase75_schema import BASE,NEW
SQL=(ROOT/'Database/install.sql').read_text()
VERIFY=(ROOT/'Database/verify.sql').read_text()
class FreshInstall(unittest.TestCase):
 def test_table_inventory(self):
  tables=re.findall(r'(?im)^CREATE TABLE\s+(\w+)',SQL)
  self.assertEqual(len(tables),76);self.assertEqual(set(tables),BASE|NEW)
 def test_single_terminal_exit_no_includes(self):
  self.assertEqual(len(re.findall(r'(?im)^EXIT\s+SUCCESS\s*$',SQL)),1)
  self.assertNotRegex(SQL,r'(?m)^\s*@@?')
  self.assertLess(SQL.index('STOP: owner schema is not empty'),SQL.index('CREATE TABLE LMS_USER'))
 def test_recovered_clob_trigger(self):
  s=SQL.split('CREATE OR REPLACE TRIGGER TRG_E73_GROUP_COPY',1)[1].split('\n/\n',1)[0]
  self.assertIn('BEFORE DELETE OR UPDATE ON ASSIGNMENT_SUBMISSION',s);self.assertNotIn('UPDATE OF',s);self.assertIn('DBMS_LOB.COMPARE',s)
 def test_final_compile_and_validation(self):
  s=SQL.split('-- BEGIN INSTALL SECTION: Migration34/34_apply.sql',1)[1]
  self.assertLess(s.index('DBMS_UTILITY.COMPILE_SCHEMA'),s.index('-- BEGIN INSTALL SECTION: Migration34/34_postflight.sql'))
  self.assertIn('EFFECTIVE_DUE_AT_SUBMISSION',s);self.assertIn('GRANT_STATE',s)
  self.assertIn('ATLAS_FRESH_INSTALL_76_TABLES',SQL)
 def test_verify_read_only(self):
  self.assertNotRegex(VERIFY,r'(?im)^\s*(CREATE|ALTER|DROP|INSERT|UPDATE|DELETE|TRUNCATE)\s')
  self.assertIn('ATLAS_DATABASE_VERIFIED',VERIFY)
 def test_no_old_upgrade_scripts(self):
  self.assertFalse(list((ROOT/'Database').glob('Migration*')))
  self.assertFalse(list(ROOT.glob('RUN_PHASE*')))
if __name__=='__main__':unittest.main()
