import importlib.util
import unittest
from pathlib import Path
from administration.phase48_inventory import BASE_TABLES, ADDITIONS, MARKERS, expected_tables,expected_markers,owner_stage,visible_schema,compare_upgrade
ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('phase48_inspect',ROOT/'scripts/phase48_inspect_inventory.py')
parser=importlib.util.module_from_spec(spec);spec.loader.exec_module(parser)

def inventory(stage):
    return '\n'.join([*(f'META|{k}|0' for k in sorted(parser.META)),*(f'TABLE|{k}|0' for k in sorted(expected_tables(stage))),*(f'MARKER|{k}' for k in sorted(expected_markers(stage))),'PASS: PHASE48_OWNER_INVENTORY_COMPLETE'])

class InventoryTests(unittest.TestCase):
    def test_all_stages(self):
        for stage,n in zip(range(26,31),(56,57,61,61,62)):
            with self.subTest(stage=stage):
                self.assertEqual(len(expected_tables(stage)),n)
                self.assertEqual(owner_stage(expected_tables(stage),expected_markers(stage)),stage)
    def test_bad_stage(self):
        with self.assertRaises(ValueError):expected_tables(31)
    def test_wrong_table_same_count(self):
        with self.assertRaises(ValueError):owner_stage((BASE_TABLES-{'STUDENT'})|{'OTHER'},set())
    def test_partial_queue(self):
        with self.assertRaises(ValueError):owner_stage(expected_tables(27),set())
    def test_partial_guard(self):
        with self.assertRaises(ValueError):owner_stage(expected_tables(29),expected_markers(28)|{'TRG_E46_DUP_ACTIVE'})
    def test_future_marker(self):
        with self.assertRaises(ValueError):owner_stage(BASE_TABLES,{'EDU41_POLICY_JSON'})
    def test_missing_marker(self):
        with self.assertRaises(ValueError):owner_stage(expected_tables(30),expected_markers(30)-{'IX_E47_HOLD_TERM'})
    def test_full_chain(self):
        before={k:5 for k in BASE_TABLES}
        for stage in range(27,31):
            after={**before,**{k:0 for k in ADDITIONS[stage]}}
            compare_upgrade(before,after,stage);before=after
    def test_changed_count(self):
        before={k:1 for k in BASE_TABLES};after={**before,'EDU41_WAITLIST':0,'STUDENT':2}
        with self.assertRaises(ValueError):compare_upgrade(before,after,27)
    def test_nonempty_new_table(self):
        before={k:1 for k in BASE_TABLES}
        with self.assertRaises(ValueError):compare_upgrade(before,{**before,'EDU41_WAITLIST':1},27)
    def test_missing_after_table(self):
        before={k:1 for k in BASE_TABLES};after={**before,'EDU41_WAITLIST':0};del after['STUDENT']
        with self.assertRaises(ValueError):compare_upgrade(before,after,27)

class VisibilityTests(unittest.TestCase):
    def test_all_disabled_after_migration(self):
        r=visible_schema(expected_tables(30),{});self.assertEqual(r['status'],'PASS');self.assertEqual(r['visible_stage'],'30');self.assertTrue(all(f['status']=='DISABLED' for f in r['features']))
    def test_baseline_disabled(self):
        r=visible_schema(BASE_TABLES,{});self.assertEqual(r['status'],'PASS');self.assertFalse(any(f['tables_visible'] for f in r['features']))
    def test_enabled_missing(self):
        for flag in ('registration','academic','holds'):
            with self.subTest(flag=flag):self.assertEqual(visible_schema(BASE_TABLES,{flag:True})['status'],'REVIEW')
    def test_flags_not_installation_proof(self):
        r=visible_schema(expected_tables(30),{'registration':True,'academic':True,'holds':True});self.assertEqual(r['status'],'PASS');self.assertIn('do not establish',r['note'])
    def test_stage_28_or_29(self):
        self.assertEqual(visible_schema(expected_tables(28),{})['visible_stage'],'28 or 29')
    def test_unexpected_table(self):
        r=visible_schema(BASE_TABLES|{'UNKNOWN'},{});self.assertEqual(r['status'],'REVIEW');self.assertEqual(r['unexpected_tables'],['UNKNOWN'])
    def test_missing_table(self):
        r=visible_schema(BASE_TABLES-{'STUDENT'},{});self.assertEqual(r['status'],'REVIEW');self.assertEqual(r['missing_baseline_tables'],['STUDENT'])
    def test_partial_academic(self):
        self.assertEqual(visible_schema(expected_tables(27)|{'EDU45_PROJECT'},{'academic':True})['status'],'REVIEW')

class ParserTests(unittest.TestCase):
    def test_all_stages(self):
        for n in range(26,31):self.assertEqual(parser.parse_inventory(inventory(n))[0],n)
    def test_missing_end(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(26).replace('PASS: PHASE48_OWNER_INVENTORY_COMPLETE',''))
    def test_oracle_error(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(26)+'\nORA-00942: missing table')
    def test_sqlplus_error(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(26)+'\nSP2-0734: unknown command')
    def test_nonzero_metadata(self):
        for k in parser.META:
            with self.subTest(key=k), self.assertRaises(ValueError):parser.parse_inventory(inventory(26).replace(f'META|{k}|0',f'META|{k}|1'))
    def test_missing_metadata(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(26).replace('META|DATAPUMP_JOBS|0',''))
    def test_duplicate_table(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(26)+'\nTABLE|STUDENT|0')
    def test_duplicate_marker(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(27)+'\nMARKER|EDU41_POLICY_JSON')
    def test_malformed_count(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(26).replace('TABLE|STUDENT|0','TABLE|STUDENT|-1'))
    def test_marker_mismatch(self):
        with self.assertRaises(ValueError):parser.parse_inventory(inventory(29).replace('MARKER|TRG_E46_DUP_ACTIVE',''))

class SourceTests(unittest.TestCase):
    def test_operations_bound_inventory(self):
        s=(ROOT/'Backend/administration/operations.py').read_text();self.assertIn('SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER=?',s);self.assertIn('visible_schema(names, flags)',s)
    def test_admin_health_uses_current_baseline_and_closes_cursor(self):
        s=(ROOT/'Backend/core/views.py').read_text();self.assertIn('EXPECTED_TABLES = BASE_TABLES',s);self.assertIn('visible_schema(visible, flags)',s);self.assertIn('cursor.close()',s);self.assertIn('permission_classes = [IsAdmin]',s)
