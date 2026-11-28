"""Phase37 isolated official-pool tests: no database, no Django, no writes."""
import ast
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[1]

class ValidationError(Exception):pass
class BusinessRuleError(Exception):pass
class PermissionDeniedError(Exception):pass
class NotFoundError(Exception):pass

core=types.ModuleType('core')
exc=types.ModuleType('core.exceptions')
exc.ValidationError=ValidationError
exc.BusinessRuleError=BusinessRuleError
sys.modules.setdefault('core',core)
sys.modules['core.exceptions']=exc
quiz=types.ModuleType('quiz');quiz.__path__=[str(ROOT)]
sys.modules.setdefault('quiz',quiz)
for name in ('question_pool','official_forms'):
 spec=importlib.util.spec_from_file_location('quiz.'+name,ROOT/(name+'.py'))
 module=importlib.util.module_from_spec(spec);sys.modules['quiz.'+name]=module;spec.loader.exec_module(module)
from quiz.official_forms import official_pool_report

def rows(n=12,marks='2.00'):
 result=[]
 for qid in range(1,n+1):
  for option in range(1,5):
   result.append({'question_id':qid,'question_type':'MCQ_SINGLE','question_marks':marks,
     'option_id':qid*10+option,'is_correct':'Y' if option==2 else 'N'})
 return result

class OfficialPoolPolicy(unittest.TestCase):
 def test_valid_equal_marks_match_component(self):
  result=official_pool_report(rows(),5,'10.00')
  self.assertTrue(result['eligible']);self.assertEqual(result['pool_size'],12)
  self.assertNotIn('is_correct',str(result));self.assertNotIn('option_id',str(result))
 def test_wrong_component_max_fails_closed(self):
  self.assertFalse(official_pool_report(rows(),5,'11')['eligible'])
 def test_invalid_answer_key_fails_closed(self):
  r=rows();r[1]['is_correct']='N'
  self.assertFalse(official_pool_report(r,5,'10')['eligible'])
 def test_non_mcq_rejected(self):
  r=rows();r[0]['question_type']='CODING'
  self.assertFalse(official_pool_report(r,5,'10')['eligible'])
 def test_ineligible_marks_and_more_than_pool(self):
  for marks in ('NaN','Infinity','0','1.234'):
   with self.subTest(marks=marks):self.assertFalse(official_pool_report(rows(12,marks),5,'10')['eligible'])
  self.assertFalse(official_pool_report(rows(4),5,'10')['eligible'])
 def test_none_does_not_enable(self):
  self.assertFalse(official_pool_report(rows(),None,10)['eligible'])
 def test_no_student_fields(self):
  report=official_pool_report(rows(),5,'10')
  for key in ('answer','student_id','option_text','correct_option','expected_output'):
   self.assertNotIn(key,report)

class OfficialActivation(unittest.TestCase):
 def setup_fn(self):
  tree=ast.parse((ROOT/'services.py').read_text(encoding='utf-8'))
  cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='QuizService')
  method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='official_question_pool')
  method.decorator_list=[]
  namespace={'Roles':types.SimpleNamespace(INSTRUCTOR='INSTRUCTOR'),'ValidationError':ValidationError,
   'BusinessRuleError':BusinessRuleError,'NotFoundError':NotFoundError,'PermissionDeniedError':PermissionDeniedError,
   'require_role':Mock(side_effect=lambda actual,allowed:None if actual in allowed else (_ for _ in ()).throw(PermissionDeniedError())),
   'validate_positive_integer':Mock(),
   'lock_quiz_for_authoring':Mock(return_value={'quiz_id':4}),
   'get_quiz_context':Mock(return_value={'component_id':9,'offering_id':2,'question_draw_count':None}),
   'instructor_owns_offering':Mock(return_value=True),'get_component':Mock(return_value={'component_type':'QUIZ','max_marks':10}),
   'quiz_has_attempts':Mock(return_value=False),'validate_draw_count':sys.modules['quiz.question_pool'].validate_draw_count,
   'get_quiz_content_rows':Mock(return_value=rows()),'official_pool_report':official_pool_report,
   'set_quiz_draw_count':Mock(return_value=1)}
  exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),str(ROOT/'services.py'),'exec'),namespace)
  return namespace,namespace['official_question_pool']
 def test_preview_read_only_then_activate(self):
  ctx,fn=self.setup_fn();r=fn('INSTRUCTOR',8,4,5,dry_run=True)
  self.assertEqual(r['status'],'PREVIEW_ONLY');ctx['set_quiz_draw_count'].assert_not_called()
  r=fn('INSTRUCTOR',8,4,5,dry_run=False,acknowledge=True)
  self.assertEqual(r['status'],'ACTIVE');ctx['set_quiz_draw_count'].assert_called_once_with(4,5)
 def test_reject_students_foreign_offering_and_started_attempt(self):
  c,fn=self.setup_fn()
  with self.assertRaises(PermissionDeniedError):fn('STUDENT',8,4,5)
  c['instructor_owns_offering'].return_value=False
  with self.assertRaises(PermissionDeniedError):fn('INSTRUCTOR',8,4,5)
  c['instructor_owns_offering'].return_value=True
  c['quiz_has_attempts'].return_value=True
  with self.assertRaises(BusinessRuleError):fn('INSTRUCTOR',8,4,5)
  c['set_quiz_draw_count'].assert_not_called()
 def test_confirmation_is_required_and_invalid_fails_closed(self):
  c,fn=self.setup_fn()
  with self.assertRaises(ValidationError):fn('INSTRUCTOR',8,4,5,dry_run=False)
  c['get_component'].return_value={'component_type':'QUIZ','max_marks':11}
  with self.assertRaises(BusinessRuleError):fn('INSTRUCTOR',8,4,5,dry_run=False,acknowledge=True)
  c['set_quiz_draw_count'].assert_not_called()
 def test_disable_only_without_attempts(self):
  c,fn=self.setup_fn()
  result=fn('INSTRUCTOR',8,4,None,dry_run=False,acknowledge=True)
  self.assertEqual(result['status'],'DISABLED')
  c['set_quiz_draw_count'].assert_called_with(4,None)
 def test_cannot_change_practice_pool_with_official_endpoint(self):
  c,fn=self.setup_fn();c['get_quiz_context'].return_value={'component_id':None,'offering_id':2}
  with self.assertRaises(ValidationError):fn('INSTRUCTOR',8,4,5)

if __name__=='__main__':unittest.main()
