"""Read-only workload policy tests with the actual function source extracted."""
import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Backend'))
from core.exceptions import BusinessRuleError, PermissionDeniedError,ValidationError
from academic_suite.policy import identifier

def source_function(name, env):
    file=ROOT/'Backend/academic_suite/grading_workload.py'
    tree=ast.parse(file.read_text())
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(file),'exec'),env)
    return env[name]

class GradingWorkloadSecurity(unittest.TestCase):
    def base(self):
        env=dict(identifier=identifier,BusinessRuleError=BusinessRuleError,
           PermissionDeniedError=PermissionDeniedError,
           instructor_offerings=Mock(return_value=[{'offering_id':3,'course_code':'CS101','section_code':'A'}]),
           fetch_all=Mock(side_effect=[[{'activity_id':17,'title':'Homework','submitted_count':3,'pending_count':1,'reviewed_count':2}],
                                       [{'activity_id':23,'title':'Quiz','submitted_count':4,'pending_count':2,'reviewed_count':2}]]),
           t=lambda x:'EDUSPHERE_OWNER.'+x,MAX_OFFERINGS=40,MAX_ACTIVITIES=100,ValidationError=ValidationError)
        source_function('safe_identifier',env)
        source_function('project_workload',env)
        source_function('grading_workload',env)
        return env

    def test_no_student_or_mark_properties_returned(self):
        e=self.base(); f=e['grading_workload']; instructor=types.SimpleNamespace(role='INSTRUCTOR',user_id=5,instructor_id=6)
        out=f(instructor)
        self.assertEqual(out['totals']['pending'],3)
        self.assertEqual(out['activities'][0]['kind'],'QUIZ')
        self.assertNotIn('student_id',str(out))
        self.assertNotIn('marks_obtained',str(out))
        self.assertNotIn('answer_key',str(out))
        sql=e['fetch_all'].call_args_list[0].args[0]
        self.assertIn('ROW_NUMBER() OVER',sql)
        self.assertIn('s.SUBMISSION_VERSION DESC',sql)

    def test_denied_roles_and_nonassigned_offering(self):
        e=self.base();f=e['grading_workload']
        for role in ['STUDENT','ADMIN',None]:
            with self.assertRaises(PermissionDeniedError):f(types.SimpleNamespace(role=role,user_id=5,instructor_id=6))
        instructor=types.SimpleNamespace(role='INSTRUCTOR',user_id=5,instructor_id=6)
        with self.assertRaises(PermissionDeniedError):f(instructor,99)
        e['fetch_all'].assert_not_called()

    def test_bounded_offering_list(self):
        e=self.base();e['instructor_offerings'].return_value=[{'offering_id':i+1,'course_code':'CS','section_code':'A'} for i in range(41)]
        with self.assertRaises(BusinessRuleError):e['grading_workload'](types.SimpleNamespace(role='INSTRUCTOR',user_id=5,instructor_id=6))
        e['fetch_all'].assert_not_called()

    def test_single_offering_when_large_inventory(self):
        e=self.base();e['instructor_offerings'].return_value=[{'offering_id':i+1,'course_code':'CS','section_code':'A'} for i in range(41)]
        r=e['grading_workload'](types.SimpleNamespace(role='INSTRUCTOR',user_id=5,instructor_id=6),41)
        self.assertEqual(len(r['offerings']),1)
        self.assertEqual(r['offerings'][0]['offering_id'],41)
        self.assertEqual(e['fetch_all'].call_count,2)

    def test_malformed_offering_id_is_a_validation_error(self):
        e=self.base()
        with self.assertRaises(ValidationError):e['grading_workload'](types.SimpleNamespace(role='INSTRUCTOR',user_id=5,instructor_id=6),'nonsense')
        e['fetch_all'].assert_not_called()

    def test_unsafe_aggregate_rejected(self):
        e=self.base();f=e['project_workload']
        with self.assertRaises(BusinessRuleError):f('ASSIGNMENT',{'offering_id':1,'course_code':'CS','section_code':'A'},
            [{'activity_id':3,'title':'A','pending_count':4,'reviewed_count':0,'submitted_count':2}])
        safe=f('ASSIGNMENT',{'offering_id':1,'course_code':'CS','section_code':'A'},
            [{'activity_id':3,'title':'A','pending_count':0,'reviewed_count':0,'submitted_count':0,'secret':'hidden'}])
        self.assertNotIn('secret',safe[0])

if __name__=='__main__':unittest.main()
