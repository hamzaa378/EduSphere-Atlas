"""Offline preview.2 authoring and grading tests; no Oracle or Docker required."""
import ast, json, sys, types, unittest
from contextlib import nullcontext
from decimal import Decimal, InvalidOperation
from pathlib import Path
from unittest.mock import Mock, patch
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError, NotFoundError
from accounts.authorization import require_role
from core.constants import Roles
from quiz import coding_judge as judge
ROOT=Path(__file__).resolve().parents[1]
USER=types.SimpleNamespace(role='INSTRUCTOR',user_id=9,instructor_id=5)
Q={'question_text':'Two plus two?','question_type':'MCQ_SINGLE','options':[{'text':'4','correct':True},{'text':'5','correct':False}]}

def load_funcs(path, names, env, cls=None):
    tree=ast.parse(path.read_text());body=tree.body if not cls else next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls).body
    nodes=[n for n in body if isinstance(n,ast.FunctionDef) and n.name in names]
    for n in nodes:n.decorator_list=[]
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),str(path),'exec'),env)
    return env

class ImportTests(unittest.TestCase):
    def env(self):
        import re, hmac
        from quiz.rc3b_exchange import TYPES, EXTRA_TYPES, extra_config, persist_extra
        svc=Mock();svc.question_bank.return_value=[];svc.create_question.return_value={'question_id':10}
        return load_funcs(ROOT/'bulk_import.py',('normalize_import','question_fingerprint','run_import'),dict(re=re,ValidationError=ValidationError,Roles=Roles,require_role=require_role,oracle_transaction=nullcontext,QuizService=svc,MAX_IMPORT=50,MAX_TEXT=12000,validate_config=judge.validate_config,CodingConfigurationError=judge.CodingConfigurationError,TYPES=TYPES,EXTRA_TYPES=EXTRA_TYPES,extra_config=extra_config,persist_extra=persist_extra,hmac=hmac,preview_token=lambda user,prepared:'test-token'))
    def test_preview_individual_errors_and_row_indices(self):
        e=self.env();r=e['run_import'](USER,{'dry_run':True,'questions':[Q,{'import_row_error':'bad'},dict(Q),dict(Q,question_text='Different?')]})
        self.assertEqual(r['count'],2);self.assertEqual([x['row'] for x in r['errors']],[2,3]);self.assertEqual([x['row'] for x in r['preview']],[1,4]);e['QuizService'].create_question.assert_not_called()
    def test_commit_invalid_rejected(self):
        e=self.env()
        with self.assertRaises(ValidationError):e['run_import'](USER,{'dry_run':False,'questions':[Q,{'import_row_error':'bad'}]})
        e['QuizService'].create_question.assert_not_called()
    def test_commit_selected_rows(self):
        e=self.env();r=e['run_import'](USER,{'dry_run':False,'questions':[Q]});self.assertEqual(r['created_ids'],[10]);e['QuizService'].create_question.assert_called_once()
    def test_duplicate_preview_and_explicit_copy(self):
        e=self.env();e['QuizService'].question_bank.return_value=[dict(Q,question_id=3)]
        self.assertEqual(e['run_import'](USER,{'dry_run':True,'questions':[Q]})['duplicates'][0]['row'],1)
        with self.assertRaises(ValidationError):e['run_import'](USER,{'dry_run':False,'questions':[Q]})
        self.assertEqual(e['run_import'](USER,{'dry_run':False,'questions':[Q],'acknowledge_duplicates':True})['count'],1)
    def test_denied(self):
        e=self.env()
        with self.assertRaises(PermissionDeniedError):e['run_import'](types.SimpleNamespace(role='STUDENT'),{'dry_run':True,'questions':[Q]})
        e['QuizService'].question_bank.assert_not_called()

class RemovalTests(unittest.TestCase):
    def env(self, block=''):
        def fetch(sql,params):
            if 'FOR UPDATE' in sql:return {'question_id':params[0],'problem_root_id':11 if block=='version' else None}
            if 'ACTIVITY_LOG' in sql:return None if block=='owner' else {'ok':1}
            if block and block in sql:return {'ok':1}
            return None
        return load_funcs(ROOT/'question_removal.py',('delete_unused_questions',),dict(ValidationError=ValidationError,BusinessRuleError=BusinessRuleError,PermissionDeniedError=PermissionDeniedError,Roles=Roles,require_role=require_role,oracle_transaction=nullcontext,fetch_one=Mock(side_effect=fetch),execute=Mock(return_value=1),log_activity=Mock(),t=lambda x:x))
    def test_remove_sorted_atomically(self):
        e=self.env();r=e['delete_unused_questions'](USER,{'question_ids':[8,3],'confirm':True});self.assertEqual(r['count'],2);self.assertEqual([c.args[1] for c in e['fetch_one'].call_args_list if 'FOR UPDATE' in c.args[0]],[(3,),(8,)]);self.assertEqual(e['execute'].call_count,8);self.assertEqual(e['log_activity'].call_count,2)
    def test_protected_references(self):
        for flag in ('QUIZ_QUESTION','QUIZ_RESPONSE','QUIZ_QUESTION_GRADE','JSON_TABLE','PROBLEM_ROOT_ID=?','version'):
            e=self.env(flag)
            with self.subTest(flag=flag),self.assertRaises(BusinessRuleError):e['delete_unused_questions'](USER,{'question_ids':[8],'confirm':True})
            e['execute'].assert_not_called()
    def test_owner_and_student_denied(self):
        e=self.env('owner')
        with self.assertRaises(PermissionDeniedError):e['delete_unused_questions'](USER,{'question_ids':[8],'confirm':True})
        with self.assertRaises(PermissionDeniedError):e['delete_unused_questions'](types.SimpleNamespace(role='STUDENT'),{'question_ids':[8],'confirm':True})
        e['execute'].assert_not_called()
    def test_bad_ids_and_confirmation(self):
        for ids,confirm in (([True],True),([8,8],True),([8],False),([],True)):
            e=self.env()
            with self.assertRaises(ValidationError):e['delete_unused_questions'](USER,{'question_ids':ids,'confirm':confirm})
            e['fetch_one'].assert_not_called()

class CodingTests(unittest.TestCase):
    def test_comparison_and_alternatives(self):
        ns=load_funcs(ROOT/'judge'/'worker.py',('_normalize','output_matches'),{})
        matches=ns['output_matches'];case={'expected_output':'1 2','accepted_outputs':['2 1']}
        self.assertTrue(matches('2 1\n',case));self.assertFalse(matches('1  2',case));self.assertTrue(matches('1\n  2',dict(case,comparison='tokens')));self.assertFalse(matches('1 2 3',dict(case,comparison='tokens')))
        self.assertTrue(matches('',{'expected_output':''}));self.assertFalse(matches('unexpected',{'expected_output':''}))
    def test_config_retains_alternatives(self):
        config={'languages':['python'],'tests':[{'input':'','expected_output':'a','accepted_outputs':['b'],'comparison':'tokens'}]}
        self.assertEqual(judge.validate_config(config)['tests'][0]['accepted_outputs'],['b'])
        for bad in ({'comparison':'arbitrary'},{'accepted_outputs':'b'},{'accepted_outputs':[4]},{'accepted_outputs':['a']*9}):
            with self.assertRaises(judge.CodingConfigurationError):judge.validate_config({'languages':['python'],'tests':[dict(config['tests'][0],**bad)]})
    def test_old_worker_rejected_for_advanced_comparison(self):
        settings=types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE='trusted:1')
        conf=types.ModuleType('django.conf');conf.settings=settings
        spec=json.dumps({'languages':['python'],'tests':[{'input':'','expected_output':'a','accepted_outputs':['b'],'weight':1}]})
        answer=json.dumps({'language':'python','code':'print("b")'});report={'status':'graded','passed':1,'total':1,'passed_weight':1,'total_weight':1}
        with patch.dict(sys.modules,{'django':types.ModuleType('django'),'django.conf':conf}),patch.object(judge.shutil,'which',return_value='docker'),patch.object(judge,'bounded_run') as run:
            run.return_value=types.SimpleNamespace(returncode=0,stdout=json.dumps(report))
            with self.assertRaises(judge.JudgeUnavailable):judge.evaluate_code(spec,answer,10)
            run.return_value.stdout=json.dumps(dict(report,comparison_protocol=2));self.assertEqual(judge.evaluate_code(spec,answer,10)[0],Decimal('10.00'))
    def test_review_optional_coding_and_required_long_text(self):
        grading={'grading_id':3,'grading_status':'AUTO_GRADED','component_id':5,'quiz_id':6,'student_id':4,'max_marks':10}
        grades=[{'question_id':1,'question_type':'CODING','marks_awarded':2,'max_marks':5},{'question_id':2,'question_type':'LONG_TEXT','marks_awarded':0,'max_marks':5}]
        fake=types.ModuleType('quiz.auto_grader');fake.lock_quiz_enrollment=Mock()
        ns=load_funcs(ROOT/'services.py',('review_grading',),dict(Decimal=Decimal,InvalidOperation=InvalidOperation,ValidationError=ValidationError,BusinessRuleError=BusinessRuleError,PermissionDeniedError=PermissionDeniedError,NotFoundError=NotFoundError,Roles=Roles,require_role=require_role,get_grading_for_attempt=Mock(return_value=grading),get_quiz_context=Mock(return_value={'offering_id':7}),instructor_owns_offering=Mock(return_value=True),get_enrollment_context_for_quiz_attempt=Mock(return_value={'enrollment_id':12}),get_question_grades=Mock(return_value=grades),set_question_grade=Mock(return_value=1),update_grading_review=Mock(return_value=1),synchronize_quiz_component_mark=Mock(),log_activity=Mock()),'QuizService')
        # Execute original method with package context for its relative import.
        from quiz.grading_revision import grading_revision, require_grading_revision
        ns['require_grading_revision']=require_grading_revision
        revision=grading_revision(grading,grades)
        ns['__package__']='quiz';fn=ns['review_grading'];long={'question_id':2,'marks_awarded':3,'feedback':'Good explanation'};code={'question_id':1,'marks_awarded':5,'feedback':'Alternative valid algorithm'}
        with patch.dict(sys.modules,{'quiz.auto_grader':fake}):
            with self.assertRaises(ValidationError):fn(9,5,'INSTRUCTOR',2,question_reviews=[code],expected_revision=revision)
            self.assertEqual(fn(9,5,'INSTRUCTOR',2,question_reviews=[long],expected_revision=revision)['final_marks'],5)
            self.assertEqual(fn(9,5,'INSTRUCTOR',2,question_reviews=[long,code],expected_revision=revision)['final_marks'],8)
            with self.assertRaises(ValidationError):fn(9,5,'INSTRUCTOR',2,question_reviews=[long,dict(code,marks_awarded=6)],expected_revision=revision)
        ns['log_activity'].assert_called_once()

if __name__=='__main__':unittest.main()
