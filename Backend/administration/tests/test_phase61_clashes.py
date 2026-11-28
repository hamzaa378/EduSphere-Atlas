import unittest
from types import SimpleNamespace
from administration.phase61_clashes import preview,MAX_ROWS
from core.exceptions import BusinessRuleError, PermissionDeniedError,ValidationError,NotFoundError
from unittest.mock import patch

admin=SimpleNamespace(role='ADMIN',is_authenticated=True)
def row(o,s,start='09:00',end='10:00',day='MONDAY',term=1,status='OPEN'):
    return dict(offering_id=o,student_id=s,semester_id=term,offering_status=status,course_code=f'C{o}',section_code='A',slot_day=day,start_time=start,end_time=end)
def run(rows,proposal=None):return preview(admin,1,{'proposal':proposal},lambda t:rows)

class ClashTests(unittest.TestCase):
    def test_counts(self):
        r=run([row(1,1),row(2,1),row(3,1),row(1,2),row(2,2)])['current'];self.assertEqual(r['conflicting_pair_count'],3);self.assertEqual(r['distinct_affected_students'],2);self.assertEqual(r['conflicting_pairs'][0]['affected_students'],2)
    def test_no_shared(self):self.assertEqual(run([row(1,1),row(2,2)])['current']['conflicting_pair_count'],0)
    def test_touch(self):self.assertEqual(run([row(1,1),row(2,1,'10:00','11:00')])['current']['conflicting_pair_count'],0)
    def test_unknown(self):
        r=run([row(1,1,day=None),row(2,1),row(3,None,day=None)])['current'];self.assertEqual(r['students_with_unknown_slots'],1);self.assertEqual(len(r['unknown_slot_offerings']),2)
    def test_proposal(self):
        p=run([row(1,1),row(2,1)],dict(offering_id=2,slot_day='TUESDAY',start_time='09:00',end_time='10:00'));self.assertEqual(p['current']['conflicting_pair_count'],1);self.assertEqual(p['proposed']['conflicting_pair_count'],0)
    def test_foreign(self):
        with self.assertRaises(NotFoundError):run([row(1,1)],dict(offering_id=2,slot_day='MONDAY',start_time='09:00',end_time='10:00'))
    def test_invalid(self):
        with self.assertRaises(ValidationError):run([],dict(offering_id=1,slot_day='MONDAY',start_time='10:00',end_time='09:00'))
    def test_denied(self):
        with self.assertRaises(PermissionDeniedError):preview(SimpleNamespace(role='STUDENT',is_authenticated=True),1,{'proposal':None},lambda t:self.fail('repository called'))
    def test_inconsistent(self):
        for rows in ([row(1,1),row(1,1)],[row(1,None),row(1,2)],[row(1,1,term=2)],[row(1,1,status='CLOSED')],[row(1,1),row(1,2,day='TUESDAY')]):
            with self.subTest(rows=rows),self.assertRaises(BusinessRuleError):run(rows)
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):run([row(1,1)]*(MAX_ROWS+1))
        with patch('administration.phase61_clashes.MAX_PAIRS',0),self.assertRaises(BusinessRuleError):run([row(1,1),row(2,1)])
    def test_invalid_type(self):
        with self.assertRaises(ValidationError):run([],dict(offering_id=1,slot_day=[],start_time="09:00",end_time="10:00"))
    def test_findings_limit(self):
        with patch("administration.phase61_clashes.MAX_FINDINGS",0),self.assertRaises(BusinessRuleError):run([row(1,1),row(2,1)])
    def test_empty(self):self.assertEqual(run([])['enrolled_student_count'],0)
    def test_private(self):self.assertNotIn('student_id',str(run([row(1,123456),row(2,123456)])))
    def test_sql_contract(self):
        from pathlib import Path
        s=(Path(__file__).resolve().parents[1]/'phase61_clash_views.py').read_text();self.assertIn('o.SEMESTER_ID=?',s);self.assertIn("e.ENROLLMENT_STATUS='ENROLLED'",s);self.assertIn('permission_classes=[IsAdmin]',s);self.assertNotIn('execute(',s)
