from unittest import TestCase
from unittest.mock import Mock
from pathlib import Path
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from assignments.phase52_compare import compare_versions

class ComparisonTests(TestCase):
    def setUp(self):
        self.repo=Mock()
        self.repo.get_assignment.return_value={'offering_id':9}
        self.repo.student_has_assignment_offering.return_value=True
        self.repo.instructor_owns_offering.return_value=True
        self.rows=[dict(submission_id=i,assignment_id=4,student_id=7,submission_version=v,submitted_at='2026-01-01',submission_kind='TEXT',submission_text='hello'+str(v),feedback='private',auto_marks=8,file_url='secret') for i,v in [(15,2),(12,1)]]
        self.repo.get_comparison_versions.return_value=self.rows
    def compare(self,role='STUDENT',student=7,instructor=2,assignment=4,first=12,second=15):
        return compare_versions(self.repo,role,student,instructor,assignment,first,second)
    def test_order_projection(self):
        out=self.compare();self.assertEqual([x['version'] for x in out['versions']],[1,2]);self.assertTrue(out['read_only']);self.assertEqual(set(out['versions'][0]),{'submission_id','version','submitted_at','kind','language','file_name','text'})
        self.repo.get_comparison_versions.assert_called_once_with(4,12,15,7)
    def test_instructor_scope(self):
        self.compare('INSTRUCTOR');self.repo.get_comparison_versions.assert_called_once_with(4,12,15,None)
    def test_role(self):
        with self.assertRaises(PermissionDeniedError):self.compare('ADMIN')
        self.repo.get_assignment.assert_not_called()
    def test_student_denied_before_query(self):
        self.repo.student_has_assignment_offering.return_value=False
        with self.assertRaises(PermissionDeniedError):self.compare()
        self.repo.get_comparison_versions.assert_not_called()
    def test_instructor_denied_before_query(self):
        self.repo.instructor_owns_offering.return_value=False
        with self.assertRaises(PermissionDeniedError):self.compare('INSTRUCTOR')
        self.repo.get_comparison_versions.assert_not_called()
    def test_same_id(self):
        with self.assertRaises(ValidationError):self.compare(first=15)
    def test_invalid_id(self):
        with self.assertRaises(ValidationError):self.compare(first=True)
    def test_missing(self):
        self.rows.pop()
        with self.assertRaises(NotFoundError):self.compare()
    def test_cross_student(self):
        self.rows[0]['student_id']=8
        with self.assertRaises(NotFoundError):self.compare('INSTRUCTOR')
    def test_other_student(self):
        for r in self.rows:r['student_id']=8
        with self.assertRaises(NotFoundError):self.compare()
    def test_other_assignment(self):
        self.rows[0]['assignment_id']=5
        with self.assertRaises(NotFoundError):self.compare()
    def test_duplicate_version(self):
        self.rows[0]['submission_version']=1
        with self.assertRaises(BusinessRuleError):self.compare()
    def test_file_metadata(self):
        self.rows[0].update(submission_kind='FILE',submission_file_name='report.pdf',submission_text='ignored')
        out=self.compare()['versions'][1];self.assertIsNone(out['text']);self.assertEqual(out['file_name'],'report.pdf')
    def test_legacy_metadata(self):
        self.rows[0].update(submission_kind='LEGACY_URL')
        self.assertIsNone(self.compare()['versions'][1]['text'])
    def test_text_bound(self):
        self.rows[0]['submission_text']='é'*20001
        with self.assertRaises(BusinessRuleError):self.compare()
    def test_sql_contract(self):
        p=Path(__file__).resolve().parents[1]/'repository.py'
        sql=p.read_text().split('def get_comparison_versions(',1)[1]
        self.assertIn('anchor.STUDENT_ID=s.STUDENT_ID',sql);self.assertIn('s.STUDENT_ID=?',sql);self.assertNotIn('s.SUBMISSION_FILE,',sql);self.assertNotIn('AUTO_MARKS',sql)
