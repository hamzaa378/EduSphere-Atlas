import unittest
from test_phase47_student_services import Repo, ROW, STUDENT, ADMIN
from test_phase43_academic_operations import MOD
from academic_suite.phase47_services import academic_record
from academic_suite.phase43_policy import moderation_report

class RecordReview(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def report(self):return academic_record(STUDENT,self.r)['attempt_review']
    def test_single(self):
        d=self.report();self.assertEqual(d['distinct_published_courses'],1);self.assertEqual(d['weighted_attempt_mean'],'9.00');self.assertEqual(d['repeat_course_groups'],[])
    def test_empty(self):
        self.r.rows=[];self.assertIsNone(self.report()['weighted_attempt_mean'])
    def test_cross_term(self):
        self.r.rows.append(dict(ROW,enrollment_id=108,semester_id=3,grade_point='5'));d=self.report();self.assertIsNone(d['weighted_attempt_mean']);self.assertEqual(d['graded_attempt_credits'],'6');self.assertFalse(d['repeat_course_groups'][0]['same_term_conflict']);self.assertEqual(d['repeat_course_groups'][0]['attempt_count'],2)
    def test_same_term(self):
        self.r.rows.append(dict(ROW,enrollment_id=108));self.assertTrue(self.report()['repeat_course_groups'][0]['same_term_conflict'])
    def test_distinct_weighted(self):
        self.r.rows.append(dict(ROW,enrollment_id=108,course_id=2,credits='1',grade_point='5'));self.assertEqual(self.report()['weighted_attempt_mean'],'8.00')
    def test_no_private_fields(self):
        self.r.rows.append(dict(ROW,enrollment_id=108,secret='not projected'));self.assertNotIn('secret',self.report()['repeat_course_groups'][0]['attempts'][1])
    def test_admin_same(self):self.assertEqual(academic_record(ADMIN,self.r,5)['attempt_review'],self.report())
class ModerationReview(unittest.TestCase):
    def test_empty(self):self.assertTrue(moderation_report([])['coverage']['weight_mismatch'])
    def test_totals(self):
        d=moderation_report([dict(MOD,expected_count=10,recorded_count=8,invalid_count=2)]);self.assertEqual(d['coverage'],dict(expected=10,recorded=8,missing=2,invalid=2,flagged_components=1,weight_mismatch=False));self.assertIsNone(d['components'][0]['mean_mark'])
    def test_clean(self):self.assertFalse(moderation_report([MOD])['coverage']['weight_mismatch'])
