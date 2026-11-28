import unittest
from pathlib import Path
from administration.operations_policy import classify_snapshot, EXPECTED_TABLES

class Phase16OperationsPolicyTests(unittest.TestCase):
    def test_healthy_visible_baseline(self):
        names=['EDU15_POST','EDU15_STUDY_ITEM','EDU15_TEAM','EDU15_TEAM_EVENT','EDU15_TEAM_MEMBER','EDU15_TEAM_REVISION']
        result=classify_snapshot(EXPECTED_TABLES,0,names)
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(len(result['checks']),3)
        self.assertIn('not verified',result['limitations'])

    def test_missing_table_is_review_not_false_green(self):
        result=classify_snapshot(EXPECTED_TABLES-1,0,['EDU15_POST'])
        self.assertEqual(result['status'],'REVIEW')
        self.assertIn('Missing visibility',result['checks'][2]['detail'])

    def test_invalid_object_is_review(self):
        names=['EDU15_POST','EDU15_STUDY_ITEM','EDU15_TEAM','EDU15_TEAM_EVENT','EDU15_TEAM_MEMBER','EDU15_TEAM_REVISION']
        self.assertEqual(classify_snapshot(EXPECTED_TABLES,1,names)['status'],'REVIEW')

    def test_admin_endpoint_has_strict_role_and_no_write(self):
        root=Path(__file__).resolve().parents[1]
        s=(root/'operations_views.py').read_text()
        self.assertIn('permission_classes = [IsAdmin]',s)
        self.assertIn('LMSJWTAuthentication',s)
        self.assertIn("'Cache-Control'",s)
        self.assertNotIn('def post(',s)

    def test_old_43_table_schema_must_not_be_reported_healthy(self):
        names=['EDU15_POST','EDU15_STUDY_ITEM','EDU15_TEAM','EDU15_TEAM_EVENT','EDU15_TEAM_MEMBER','EDU15_TEAM_REVISION']
        self.assertEqual(EXPECTED_TABLES,56)
        self.assertEqual(classify_snapshot(43,0,names)['status'],'REVIEW')

    def test_repository_only_whitelist_counts(self):
        root=Path(__file__).resolve().parents[1]
        s=(root/'operations.py').read_text()
        self.assertIn('STUDENT_MARK',s)
        self.assertIn('ALL_TABLES',s)
        self.assertIn('ALL_OBJECTS',s)
        self.assertNotIn('request.data',s)
if __name__=='__main__':unittest.main()
