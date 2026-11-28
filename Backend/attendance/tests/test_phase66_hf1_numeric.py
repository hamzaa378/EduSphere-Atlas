"""Oracle ODBC integral floating-point projections must not break attendance reports."""
import runpy
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from attendance.phase53_review import number, build_report
from attendance.phase65_triage import triage
from core.exceptions import BusinessRuleError

BASE=dict(enrollment_id=1,offering_id=2,student_id=3,semester_id=4,course_code='CS1',section_code='A',student_name='Example',admission_no='A1',expected=4,recorded=3,present=2,absent=1,late=0,excused=0)
ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True)
PROBE=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/phase66_readonly_probe.py'),run_name='test_probe')

def report(row):return triage(ADMIN,4,75,lambda _: [row])

class NumericCompatibility(unittest.TestCase):
    def test_integral_float(self):
        for x in (0.,1.,2147483647.):
            self.assertEqual(number(x),int(x));self.assertIs(type(number(x)),int)
    def test_other_numeric_types_preserved(self):
        for x in (1,Decimal('1.000')):self.assertEqual(number(x),1)
    def test_invalid_types_and_values(self):
        for x in (True,False,None,'1','1.0',1.01,-1.,2147483648.,float('nan'),float('inf'),-float('inf'),Decimal('NaN'),Decimal('sNaN'),Decimal('Infinity'),Decimal('1.1')):
            with self.subTest(x=x),self.assertRaises(BusinessRuleError):number(x)
    def test_driver_float_rows(self):
        row={k:float(v) if type(v) is int else v for k,v in BASE.items()}
        self.assertEqual(report(row),report(BASE))
        self.assertEqual(build_report(2,[row]),build_report(2,[BASE]))
    def test_mixed_driver_rows(self):
        row=BASE|{'enrollment_id':1.,'student_id':Decimal(3),'expected':4.,'recorded':Decimal(3),'present':2.}
        self.assertEqual(report(row),report(BASE))
    def test_fractional_identifier_rejected(self):
        for k in ('enrollment_id','student_id','offering_id','semester_id'):
            with self.subTest(k=k),self.assertRaises(BusinessRuleError):report(BASE|{k:1.5})
    def test_zero_identifier_rejected(self):
        for k in ('enrollment_id','student_id','offering_id'):
            with self.subTest(k=k),self.assertRaises(BusinessRuleError):report(BASE|{k:0.})
    def test_float_inconsistent_counts_rejected(self):
        with self.assertRaises(BusinessRuleError):report(BASE|{'recorded':2.})
    def test_float_duplicate_rejected(self):
        with self.assertRaises(BusinessRuleError):triage(ADMIN,4,75,lambda _:[BASE,BASE|{'enrollment_id':1.}])
    def test_type_summary_no_values(self):
        out=PROBE['attendance_numeric_types']([BASE|{'student_id':99999.,'course_code':'PRIVATE'}])
        self.assertEqual(out['student_id'],['float']);self.assertNotIn('99999',str(out));self.assertNotIn('PRIVATE',str(out))
        self.assertEqual(PROBE['attendance_numeric_types']([])['student_id'],[])
    def test_safe_failure(self):
        try:raise BusinessRuleError('PRIVATE student 12345 ORA-00904')
        except BusinessRuleError as exc:out=PROBE['safe_failure'](exc,'attendance_triage',{'previous':'PASS'})
        self.assertEqual(out['stage'],'attendance_triage');self.assertEqual(out['errors'][0]['oracle_codes'],['ORA-00904']);self.assertNotIn('PRIVATE',str(out));self.assertNotIn('12345',str(out));self.assertEqual(out['completed_probes'],{'previous':'PASS'})
