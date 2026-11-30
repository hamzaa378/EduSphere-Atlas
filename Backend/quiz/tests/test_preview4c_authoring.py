"""Portable authoring contract tests with repository and transaction test doubles."""
import ast
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from quiz.authoring_plan import attachment_plan, check_existing, layout_preview
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from core.constants import Roles
from accounts.authorization import require_role
from core.validators import validate_positive_integer

ROOT=Path(__file__).resolve().parents[1]
USER=SimpleNamespace(role=Roles.INSTRUCTOR,user_id=2,instructor_id=3)
MIXED={'items':[{'question_id':1,'question_marks':2.25},{'question_id':2,'question_marks':3.5}],'start_order':4}

def load(name,file,env):
    tree=ast.parse((ROOT/file).read_text())
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
    fn.decorator_list=[]
    env['__package__']='quiz'
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),file,'exec'),env)
    return env[name]

class PlannerTests(TestCase):
    def test_mixed_exact_total(self):
        self.assertEqual(attachment_plan(MIXED),[(1,4,Decimal('2.25')),(2,5,Decimal('3.5'))])
    def test_uniform_compatible(self):
        self.assertEqual(attachment_plan({'question_ids':[1,2],'start_order':1,'question_marks':1.5}),[(1,1,Decimal('1.5')),(2,2,Decimal('1.5'))])
    def test_invalid_marks(self):
        for bad in (True,0,-1,1001,float('inf'),float('nan'),0.001,'2',None):
            with self.subTest(bad=bad),self.assertRaises(ValueError): attachment_plan({'question_ids':[1],'start_order':1,'question_marks':bad})
    def test_invalid_ids_or_orders(self):
        for ids,order in [([True],1),([1,1],1),([],1),([1,2],99999),([1],0),([1],True),([1.5],1),(list(range(1,52)),1)]:
            with self.subTest(ids=ids,order=order),self.assertRaises(ValueError):attachment_plan({'question_ids':ids,'start_order':order,'question_marks':1})
    def test_ambiguous_batch_rejected(self):
        with self.assertRaises(ValueError):attachment_plan(dict(MIXED,question_ids=[1]))
    def test_duplicate_attachment_and_order(self):
        for row in ({'question_id':1,'question_order':9},{'question_id':9,'question_order':4}):
            with self.assertRaises(ValueError):check_existing(attachment_plan(MIXED),[row],pooled=False)
    def test_pool_marks_and_size(self):
        with self.assertRaises(ValueError):check_existing(attachment_plan(MIXED),[],pooled=True)
        with self.assertRaises(ValueError):check_existing(attachment_plan({'question_ids':[900],'start_order':901,'question_marks':1}),[{'question_id':i,'question_order':i,'question_marks':1} for i in range(1,501)],pooled=True)
    def test_official_limit(self):
        existing=[{'question_id':9,'question_order':1,'question_marks':4.25}]
        check_existing(attachment_plan(MIXED),existing,pooled=False,component_max=10)
        with self.assertRaises(ValueError):check_existing(attachment_plan(MIXED),existing,pooled=False,component_max=9.99)
    def test_preview_explicit_projection(self):
        base=dict(question_id=1,question_order=1,question_type='MATCHING',question_marks=2,question_text='Match',is_correct='Y',match_key='SECRET',coding_config='HIDDEN')
        rows=[dict(base,option_id=11,option_order=1,option_text='B',match_side='L'),dict(base,option_id=12,option_order=2,option_text='A',match_side='L')]
        result=layout_preview(rows)
        self.assertEqual(result[0]['options'],[{'text':'A','side':'L'},{'text':'B','side':'L'}]);self.assertNotIn('SECRET',str(result));self.assertNotIn('HIDDEN',str(result));self.assertNotIn('option_id',str(result));self.assertNotIn('is_correct',str(result))
    def test_preview_no_options(self):
        self.assertEqual(layout_preview([dict(question_id=1,question_order=1,question_type='LONG_TEXT',question_marks=2,question_text='Explain',option_id=None)])[0]['options'],[])

class ServiceTests(TestCase):
    def env(self):
        return dict(Roles=Roles,require_role=require_role,validate_positive_integer=validate_positive_integer,ValidationError=ValidationError,PermissionDeniedError=PermissionDeniedError,NotFoundError=NotFoundError,BusinessRuleError=BusinessRuleError)
    def batch(self):
        state=[];events=[];env=self.env()
        @contextmanager
        def transaction():
            events.append('begin')
            try:yield
            except Exception:state.clear();events.append('rollback');raise
            else:events.append('commit')
        env.update(attachment_plan=attachment_plan,check_existing=check_existing,oracle_transaction=transaction,lock_quiz_for_authoring=Mock(return_value=True),get_quiz_context=Mock(return_value={'offering_id':1,'component_id':None}),instructor_owns_offering=Mock(return_value=True),list_quiz_pool_items=Mock(return_value=[]),QuizService=SimpleNamespace(question_readiness=Mock(return_value={'ready':True}),add_question=Mock(side_effect=lambda **kw:state.append(kw))))
        return load('attach_questions','bulk_attach.py',env),env,state,events
    def test_batch_commits_and_uses_individual_marks(self):
        fn,env,state,events=self.batch();out=fn(USER,9,MIXED)
        self.assertEqual([s['question_marks'] for s in state],[2.25,3.5]);self.assertEqual(out['total_marks'],'5.75');self.assertEqual(events,['begin','commit'])
    def test_batch_denied_before_questions(self):
        fn,env,state,events=self.batch();env['instructor_owns_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):fn(USER,9,MIXED)
        env['list_quiz_pool_items'].assert_not_called();env['QuizService'].question_readiness.assert_not_called();self.assertFalse(state)
    def test_batch_readiness_validated_before_links(self):
        fn,env,state,events=self.batch();env['QuizService'].question_readiness.side_effect=[{'ready':True},{'ready':False}]
        with self.assertRaises(ValidationError):fn(USER,9,MIXED)
        env['QuizService'].add_question.assert_not_called();self.assertEqual(events[-1],'rollback')
    def test_batch_rolls_back_when_second_link_fails(self):
        fn,env,state,events=self.batch()
        def insert(**kw):
            if state:raise BusinessRuleError('locked')
            state.append(kw)
        env['QuizService'].add_question.side_effect=insert
        with self.assertRaises(BusinessRuleError):fn(USER,9,MIXED)
        self.assertFalse(state);self.assertEqual(events[-1],'rollback')
    def test_layout_authorization_before_content(self):
        env=self.env();env.update(get_quiz_context=Mock(return_value={'offering_id':1,'quiz_title':'Exam'}),instructor_owns_offering=Mock(return_value=False),get_quiz_content_rows=Mock(return_value=[]));fn=load('authoring_layout','services.py',env)
        for role in (Roles.STUDENT,Roles.INSTRUCTOR):
            with self.assertRaises(PermissionDeniedError):fn(role,3,4)
        env['get_quiz_content_rows'].assert_not_called();env['instructor_owns_offering'].return_value=True;self.assertEqual(fn(Roles.INSTRUCTOR,3,4)['questions'],[]);env['get_quiz_content_rows'].assert_called_once_with(4,include_correct=False)
    def duplicate(self):
        env=self.env();env.update(get_question=Mock(return_value={'question_type':'MCQ_SINGLE','question_text':'Old','topic_tag':'Algorithms'}),question_access_for_instructor=Mock(return_value=True),get_question_options=Mock(return_value=[{'option_id':1,'option_text':'A','is_correct':'Y','option_order':1},{'option_id':2,'option_text':'B','is_correct':'N','option_order':2}]),get_numeric_rule=Mock(return_value={'expected_value':5,'tolerance':0.1}),get_keywords=Mock(return_value=[{'keyword_order':1,'keyword_text':'tree'}]),create_question_option=Mock(),set_numeric_rule=Mock(),add_keyword=Mock(),set_question_topic=Mock(return_value=1),QuizService=SimpleNamespace(question_readiness=Mock(return_value={'ready':True}),create_question=Mock(return_value={'question_id':99})))
        return load('duplicate_static_question','services.py',env),env
    def test_copy_mcq_preserves_key_and_uses_new_id(self):
        fn,env=self.duplicate();self.assertEqual(fn(Roles.INSTRUCTOR,2,3,1,'New')['question_id'],99)
        env['QuizService'].create_question.assert_called_once_with(2,'New','MCQ_SINGLE',options=[{'text':'A','correct':True},{'text':'B','correct':False}]);env['set_question_topic'].assert_called_once_with(99,'Algorithms')
    def test_copy_numeric_and_keywords(self):
        fn,env=self.duplicate();env['get_question_options'].return_value=[];env['get_question'].return_value.update(question_type='NUMERICAL');fn(Roles.INSTRUCTOR,2,3,1);env['set_numeric_rule'].assert_called_once_with(99,5,0.1)
        env['get_question'].return_value.update(question_type='FILL_BLANK');fn(Roles.INSTRUCTOR,2,3,1);env['add_keyword'].assert_called_once_with(99,1,'tree')
    def test_copy_permission_variant_and_malformed_keys(self):
        fn,env=self.duplicate();env['question_access_for_instructor'].return_value=False
        with self.assertRaises(PermissionDeniedError):fn(Roles.INSTRUCTOR,2,3,1)
        env['question_access_for_instructor'].return_value=True;env['get_question'].return_value['variant_config']='{}'
        with self.assertRaises(ValidationError):fn(Roles.INSTRUCTOR,2,3,1)
        env['get_question'].return_value.pop('variant_config');env['get_question_options'].return_value[1]['is_correct']='Y'
        with self.assertRaises(ValidationError):fn(Roles.INSTRUCTOR,2,3,1)
        env['QuizService'].create_question.assert_not_called()
    def test_copy_invalid_matching_rejected(self):
        fn,env=self.duplicate();env['get_question'].return_value['question_type']='MATCHING'
        with self.assertRaises(ValidationError):fn(Roles.INSTRUCTOR,2,3,1)
        env['QuizService'].create_question.assert_not_called()
