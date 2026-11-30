"""Phase37 offline course reuse tests: real helper source, no academic writes."""
import ast
from contextlib import nullcontext
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import unittest
from academic_suite import policy
from core.exceptions import BusinessRuleError, ValidationError, PermissionDeniedError
ROOT=Path(__file__).resolve().parents[1]

def load_function(name,env):
 source=ROOT/'services.py'
 tree=ast.parse(source.read_text(encoding='utf-8'))
 node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)
 exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(source),'exec'),env)
 return env[name]

DRAFT={
 'title':'Fresh practice set','instructions':'Use your own reasoning','mode':'PRACTICE',
 'sections':[{'name':'Basics','question_ids':[31,32],'draw_count':1,'marks_each':'2'}]
}
class DraftReuseTests(unittest.TestCase):
 def test_own_draft_sanitized_and_checked(self):
  env={'fetch_one':Mock(return_value={'n':0}),
       'fetch_all':Mock(return_value=[{'title':'Fresh practice set','config_json':json.dumps({**policy.assessment_draft(DRAFT),'private_field':'MUST_NOT_COPY'})}]),
       't':lambda s:s,'BusinessRuleError':BusinessRuleError,'policy':policy,'json':json,
       '_question_access':Mock(),'valid':lambda fn,*a:fn(*a)}
  fn=load_function('_reusable_private_drafts',env)
  result=fn(SimpleNamespace(user_id=7),1,2)
  self.assertEqual(len(result),1)
  self.assertNotIn('private_field',result[0])
  env['_question_access'].assert_called_once()
  sql=env['fetch_all'].call_args.args[0]
  self.assertIn('AUTHOR_USER_ID=?',sql)
  self.assertIn("STATUS='DRAFT'",sql)
  self.assertEqual(env['fetch_all'].call_args.args[1],(1,7))
 def test_existing_target_and_malformed_draft_fail(self):
  e={'fetch_one':Mock(return_value={'n':1}),'fetch_all':Mock(),
      't':lambda s:s,'BusinessRuleError':BusinessRuleError,'policy':policy,'json':json,
      '_question_access':Mock(),'valid':lambda fn,*a:fn(*a)}
  fn=load_function('_reusable_private_drafts',e)
  with self.assertRaises(BusinessRuleError):fn(SimpleNamespace(user_id=7),1,2)
  e['fetch_all'].assert_not_called()
  e['fetch_one'].return_value={'n':0}
  e['fetch_all'].return_value=[{'title':'bad','config_json':'{not json'}]
  with self.assertRaises(BusinessRuleError):fn(SimpleNamespace(user_id=7),1,2)
 def test_commit_is_draft_only_and_transactional(self):
  calls=[]
  def fetch_one(sql,params):
   if 'COUNT(*) AS N' in sql:return {'n':0}
   if 'SELECT SCHEME_ID,SCHEME_NAME' in sql:return {'scheme_id':4,'scheme_name':'New year'}
   if 'SELECT SCHEME_ID FROM' in sql:return {'scheme_id':5}
   return {'offering_id':params[0]}
  env={'fetch_one':Mock(side_effect=fetch_one),
    'fetch_all':Mock(return_value=[{'component_name':'Homework','component_type':'ASSIGNMENT',
      'weight_percentage':'100','max_marks':'10'}]),
    '_offering_access':lambda u,s:1,'_teacher':lambda u,t:2,
    '_reusable_private_drafts':Mock(return_value=[policy.assessment_draft(DRAFT)]),
    'oracle_transaction':nullcontext,
    'execute':lambda sql,params:calls.append((sql,params)),
    'valid':lambda fn,*a:fn(*a),'policy':policy,'t':lambda s:s,
    'BusinessRuleError':BusinessRuleError,'ValidationError':ValidationError,
    'PermissionDeniedError':PermissionDeniedError}
  load_function('_lock_draft_questions',env)
  fn=load_function('course_reuse',env)
  user=SimpleNamespace(role='INSTRUCTOR',user_id=7)
  preview=fn(user,1,2,True,False,True)
  self.assertEqual(preview['assessment_draft_count'],1)
  self.assertEqual(calls,[])
  result=fn(user,1,2,False,False,True)
  self.assertEqual(result['created_assessment_drafts'],1)
  self.assertEqual([c.args[1] for c in env['fetch_one'].call_args_list if 'SELECT QUESTION_ID FROM QUESTION' in c.args[0]],[(31,),(32,)])
  self.assertEqual(len([q for q,_ in calls if 'INSERT INTO EDU31_ASSESSMENT_DRAFT' in q]),1)
  serialized=[params[-2] for q,params in calls if 'INSERT INTO EDU31_ASSESSMENT_DRAFT' in q][0]
  self.assertNotIn('private_field',serialized)
  self.assertNotIn('student_id',serialized)
  self.assertNotIn('answer_key',serialized)
 def test_student_cannot_start_reuse(self):
  e={'PermissionDeniedError':PermissionDeniedError,'ValidationError':ValidationError,
    'BusinessRuleError':BusinessRuleError}
  fn=load_function('course_reuse',e)
  with self.assertRaises(PermissionDeniedError):fn(SimpleNamespace(role='STUDENT'),1,2)
  with self.assertRaises(ValidationError):fn(SimpleNamespace(role='INSTRUCTOR'),1,2,include_assessment_drafts='true')

if __name__=='__main__': unittest.main()
