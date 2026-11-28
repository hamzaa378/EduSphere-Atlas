"""Phase 8 offline tests for immutable MCQ variants and append-only problem versions.

These tests do not connect to the main Oracle database or execute untrusted code.
"""
import ast
import json
import pathlib
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError, NotFoundError
from quiz.variants import (validate_choice_variant_config, build_choice_variant,
                           parse_snapshot, apply_grading_snapshot)
from decimal import Decimal

ROOT=pathlib.Path(__file__).resolve().parents[3]
SERVICE_SRC=ROOT/'Backend/quiz/services.py'
TREE=ast.parse(SERVICE_SRC.read_text('utf-8'))
AUTO_SRC=ROOT/'Backend/quiz/auto_grader.py'
AUTO_TREE=ast.parse(AUTO_SRC.read_text('utf-8'))
_score_node=next(x for x in AUTO_TREE.body if isinstance(x,ast.FunctionDef) and x.name=='_score_question')
_score_env={'Decimal':Decimal,'_d':lambda x:Decimal(str(x))}
exec(compile(ast.Module(body=[_score_node],type_ignores=[]),str(AUTO_SRC),'exec'),_score_env)
_score_question=_score_env['_score_question']
SERVICE=next(node for node in TREE.body if isinstance(node,ast.ClassDef) and node.name=='QuizService')
RANGES={'kind':'ARITHMETIC_MCQ','a_min':2,'a_max':8,'b_min':4,'b_max':9,
        'operation':'MULTIPLY','distractor_deltas':[-2,1,5]}
TEXT='Calculate {{a}} {{op}} {{b}}.'
IDS=[11,12,13,14]


def extracted_function(name, env, standalone=False):
    parent=TREE.body if standalone else SERVICE.body
    node=next(x for x in parent if isinstance(x,ast.FunctionDef) and x.name==name)
    stripped=ast.FunctionDef(name=node.name,args=node.args,body=node.body,
                             decorator_list=[],returns=None,type_comment=None)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[stripped],type_ignores=[])),
                 str(SERVICE_SRC),'exec'),env)
    return env[name]


class MCQArithmeticVariantTests(unittest.TestCase):
    def test_four_options_and_distinct_nonzero_offsets(self):
        self.assertEqual(validate_choice_variant_config(RANGES,TEXT,IDS)['operation'],'MULTIPLY')
        for ids in ([],[1,2,3], [1,1,3,4],[0,2,3,4]):
            with self.subTest(ids=ids),self.assertRaises(ValidationError):
                validate_choice_variant_config(RANGES,TEXT,ids)
        for delta in ([1,1,2],[0,1,2],[True,1,2],[1,2,1001],[1,2],['1',2,3]):
            with self.subTest(delta=delta),self.assertRaises(ValidationError):
                validate_choice_variant_config({**RANGES,'distractor_deltas':delta},TEXT,IDS)

    def test_no_arbitrary_code_or_extra_instructor_config(self):
        for payload in ({**RANGES,'operation':'__import__("os")'},
                        {**RANGES,'kind':'PYTHON_EVAL'},
                        {**RANGES,'a_min':10001},
                        {**RANGES,'eval':'print(1)'},
                        {**RANGES,'a_max':2,'a_min':3}):
            with self.subTest(payload=payload),self.assertRaises(ValidationError):
                validate_choice_variant_config(payload,TEXT,IDS)
        with self.assertRaises(ValidationError):
            validate_choice_variant_config(RANGES,'Compute {{a}} * {{b}}',IDS)

    def test_variants_generate_changing_question_and_answer_position(self):
        picks=iter([1,2,3])  # a=3, b=6, correct option position 3
        v=build_choice_variant(RANGES,TEXT,IDS,chooser=lambda length:next(picks))
        self.assertEqual(v['question_text'],'Calculate 3 × 6.')
        self.assertEqual(v['correct_option_id'],14)
        self.assertEqual(v['option_texts'],{'11':'16','12':'19','13':'23','14':'18'})
        self.assertEqual(len(set(v['option_texts'].values())),4)

    def test_corrupt_snapshot_rejected_and_no_fallback_to_base_key(self):
        v=build_choice_variant(RANGES,TEXT,IDS,chooser=lambda limit:0)
        payload={'version':1,'questions':{'42':v}}
        snap=parse_snapshot(json.dumps(payload))
        self.assertEqual(snap['42']['kind'],'MCQ_SINGLE')
        for bad in ({**v,'correct_option_id':99},
                    {**v,'option_texts':{'11':'a'}},
                    {**v,'correct_option_id':True},
                    {**v,'hidden_test':'secret'}):
            with self.subTest(bad=bad),self.assertRaises(BusinessRuleError):
                parse_snapshot(json.dumps({'version':1,'questions':{'42':bad}}))
        base={'question_id':42,'question_type':'MCQ_SINGLE',
              'question_text':'Original question','variant_config':json.dumps(RANGES),
              'question_marks':10,
              'options':[{'option_id':i,'is_correct':'Y' if i==14 else 'N','option_text':'placeholder'} for i in IDS]}
        with self.assertRaises(BusinessRuleError):
            apply_grading_snapshot([base.copy()],None)
        changed=apply_grading_snapshot([dict(base,options=[dict(o) for o in base['options']])],snap)[0]
        self.assertEqual(changed['question_text'],v['question_text'])
        marked={o['option_id'] for o in changed['options'] if o['is_correct']=='Y'}
        self.assertEqual(marked,{11})  # generator's correct position was 0
        marks, correct, _=_score_question(changed,{'response_text':''},[11],[],[])
        self.assertEqual((marks,correct),(10,True))
        wrong, correct, _=_score_question(changed,{'response_text':''},[14],[],[])
        self.assertEqual((wrong,correct),(0,False))
        with self.assertRaises(BusinessRuleError):
            apply_grading_snapshot([dict(base,options=[dict(o) for o in base['options'][:-1]])],snap)

    def test_mcq_snapshot_generation_locks_attempt_and_saves_once(self):
        source=[{'question_id':42,'question_type':'MCQ_SINGLE',
                 'question_text':TEXT,'variant_config':json.dumps(RANGES)}]
        saved=Mock(return_value=1)
        env={'lock_attempt_variant_snapshot':Mock(return_value={'variant_snapshot':None}),
             'get_quiz_variant_source':Mock(return_value=source),
             'get_question_options':Mock(return_value=[{'option_id':i} for i in IDS]),
             'build_choice_variant':build_choice_variant,'build_variant':Mock(),
             'save_attempt_variant_snapshot':saved,
             'json':json,'BusinessRuleError':BusinessRuleError}
        fn=extracted_function('_initialize_variants_for_new_attempt',env,standalone=True)
        fn(123,456)
        snapshot=parse_snapshot(saved.call_args.args[1])
        self.assertEqual(snapshot['42']['kind'],'MCQ_SINGLE')
        self.assertEqual(set(snapshot['42']['option_texts']),{'11','12','13','14'})
        env['lock_attempt_variant_snapshot'].return_value={'variant_snapshot':saved.call_args.args[1]}
        fn(123,456)
        saved.assert_called_once()
        env['build_variant'].assert_not_called()

    def test_student_content_and_review_only_show_variant_labels(self):
        body=SERVICE_SRC.read_text('utf-8')
        self.assertIn("options_by_id[option_id]['option_text']=label",body)
        self.assertIn("variant['option_texts'].get(str(opt['option_id'])",body)
        self.assertNotIn("question['correct_option_id']=",body)
        urls=(ROOT/'Backend/quiz/urls.py').read_text('utf-8')
        self.assertIn('QuestionChoiceVariantView',urls)
        self.assertIn('QuestionChoiceVariantPreviewView',urls)
        views=(ROOT/'Backend/quiz/views.py').read_text('utf-8')
        self.assertIn('permission_classes = [IsInstructor | IsAdmin]',views)


class VersioningTests(unittest.TestCase):
    def env(self):
        def rolecheck(role, roles):
            if role not in roles: raise PermissionDeniedError('Role denied')
        Roles=SimpleNamespace(INSTRUCTOR='INSTRUCTOR',ADMIN='ADMIN')
        source={'question_type':'CODING','question_text':'Sum pairs',
                'coding_config':json.dumps({'languages':['python'],'tests':[{'hidden':True}]}),
                'problem_root_id':None,'problem_version':None}
        env={'Roles':Roles,'require_role':rolecheck,
             'validate_positive_integer':lambda v,key: int(v)>0 or (_ for _ in ()).throw(ValidationError('invalid')),
             'get_question':Mock(return_value=source),
             'question_access_for_instructor':Mock(return_value=True),
             'lock_problem_family_root':Mock(return_value={'question_id':51,'question_type':'CODING'}),
             'latest_problem_family_version':Mock(return_value={'question_id':51,'problem_version':None}),
             'list_problem_versions':Mock(return_value=[{'question_id':51,'problem_version':1}]),
             'set_coding_config':Mock(return_value=1),
             'mark_problem_version':Mock(return_value=1),
             'parse_config':json.loads,'validate_config':lambda c:c,
             'CodingConfigurationError':Exception,'ValidationError':ValidationError,
             'BusinessRuleError':BusinessRuleError,'NotFoundError':NotFoundError,
             'PermissionDeniedError':PermissionDeniedError,'json':json}
        env['QuizService']=SimpleNamespace(create_question=Mock(return_value={'question_id':52}))
        return env

    def test_new_version_appends_independent_revision(self):
        e=self.env();fn=extracted_function('create_coding_problem_version',e)
        result=fn('INSTRUCTOR',9,3,51)
        self.assertEqual(result['version'],2)
        self.assertEqual(result['root_question_id'],51)
        e['lock_problem_family_root'].assert_called_once_with(51)
        e['mark_problem_version'].assert_called_once_with(52,51,2)
        self.assertIn('Sum pairs [v2]',e['QuizService'].create_question.call_args.args)
        self.assertNotIn('tests',result)

    def test_owner_is_required_before_any_lock_or_write(self):
        e=self.env();e['question_access_for_instructor'].return_value=False
        fn=extracted_function('create_coding_problem_version',e)
        with self.assertRaises(PermissionDeniedError):fn('INSTRUCTOR',9,3,51)
        e['lock_problem_family_root'].assert_not_called()
        e['QuizService'].create_question.assert_not_called()
        with self.assertRaises(PermissionDeniedError):fn('STUDENT',9,3,51)

    def test_stale_revision_cannot_be_extended(self):
        e=self.env();e['latest_problem_family_version'].return_value={'question_id':100,'problem_version':3}
        fn=extracted_function('create_coding_problem_version',e)
        with self.assertRaises(BusinessRuleError):fn('ADMIN',9,None,51)
        e['QuizService'].create_question.assert_not_called()

    def test_new_version_requires_saved_coding_tests(self):
        e=self.env();e['get_question'].return_value={'question_type':'CODING','question_text':'Empty','coding_config':None}
        fn=extracted_function('create_coding_problem_version',e)
        with self.assertRaises(ValidationError):fn('ADMIN',9,None,51)
        e['QuizService'].create_question.assert_not_called()

    def test_version_history_requires_owner(self):
        e=self.env();e['question_access_for_instructor'].return_value=False
        fn=extracted_function('coding_problem_history',e)
        with self.assertRaises(PermissionDeniedError):fn('INSTRUCTOR',3,9,51)
        e['list_problem_versions'].assert_not_called()


if __name__=='__main__':unittest.main()

class StudentResponseIsolationTests(unittest.TestCase):
    def test_student_receives_generated_options_without_key(self):
        from quiz.tests.test_answer_key_security import StudentContentSecurityTest
        from quiz.variants import parse_snapshot, require_snapshot
        sample=build_choice_variant(RANGES,TEXT,IDS,chooser=lambda size:0)
        fixture=StudentContentSecurityTest('test_student_question_payload_excludes_keys_and_future_columns')
        fixture.setUp()
        fixture.get_rows.return_value=[{
            'question_id':42,'question_order':1,'question_marks':10,
            'question_text':TEXT,'question_type':'MCQ_SINGLE','option_id':i,
            'option_order':j,'option_text':'placeholder',
            'is_correct':'Y' if i==14 else 'N',
        } for j,i in enumerate(IDS,1)]
        fixture.env['read_attempt_variant_snapshot']=lambda aid:{'variant_snapshot':json.dumps({'version':1,'questions':{'42':sample}})}
        fixture.env['parse_snapshot']=parse_snapshot
        fixture.env['get_quiz_variant_source']=lambda qid:[{'question_id':42,'variant_config':json.dumps(RANGES)}]
        fixture.env['require_snapshot']=require_snapshot
        fn=extracted_function('quiz_content',fixture.env)
        result=fn('STUDENT',3,None,165)
        data=json.dumps(result)
        self.assertEqual(result['questions'][0]['question_text'],sample['question_text'])
        self.assertEqual({o['option_text'] for o in result['questions'][0]['options']},set(sample['option_texts'].values()))
        for forbidden in ('correct_option_id','expected_value','option_texts','is_correct','variant_config'):
            self.assertNotIn(forbidden,data)

    def test_student_review_shows_own_choice_with_saved_generated_text(self):
        from quiz.tests.test_answer_key_security import StudentReviewSecurityTest
        fixture=StudentReviewSecurityTest('test_no_answer_keys_for_any_question_type');fixture.setUp()
        variant=build_choice_variant(RANGES,TEXT,IDS,chooser=lambda size:0)
        fixture.env['read_attempt_variant_snapshot']=lambda aid:{'variant_snapshot':json.dumps({'version':1,'questions':{'1':variant}})}
        fixture.env['parse_snapshot']=parse_snapshot
        fixture.env['get_selected_options']=lambda rid:[{'option_id':11,'option_text':'Original'}]
        fn=extracted_function('attempt_review',fixture.env)
        result=fn(3,'STUDENT',32)
        selected=result['questions'][0]['options'][0]['option_text']
        self.assertEqual(selected,variant['option_texts']['11'])
        self.assertNotIn('correct_option_id',json.dumps(result))

class ReadinessTests(unittest.TestCase):
    def env(self, question_type='MCQ_SINGLE', variants=False):
        def rolecheck(role, permitted):
            if role not in permitted:raise PermissionDeniedError('Forbidden')
        config=json.dumps(RANGES) if variants else None
        return {
            'Roles':SimpleNamespace(INSTRUCTOR='INSTRUCTOR',ADMIN='ADMIN'),
            'require_role':rolecheck,
            'validate_positive_integer':lambda v,label:None if int(v)>0 else (_ for _ in ()).throw(ValidationError('Bad ID')),
            'get_question':Mock(return_value={'question_type':question_type,'question_text':TEXT,
                                              'coding_config':None,'variant_config':config}),
            'question_access_for_instructor':Mock(return_value=True),
            'get_question_options':Mock(return_value=[{'option_id':i,'is_correct':'Y' if i==11 else 'N'} for i in IDS]),
            'get_numeric_rule':Mock(return_value={'expected_value':'8','tolerance':'0'}),
            'get_keywords':Mock(return_value=[{'keyword_text':'yes'}]),
            'parse_config':Mock(), 'validate_config':Mock(),
            'validate_variant_config':Mock(),
            'validate_choice_variant_config':validate_choice_variant_config,
            'CodingConfigurationError':Exception,'ValidationError':ValidationError,
            'PermissionDeniedError':PermissionDeniedError,'NotFoundError':NotFoundError,
            'json':json,
        }

    def test_mcq_ready_with_config_and_four_options(self):
        e=self.env(variants=True)
        report=extracted_function('question_readiness',e)('INSTRUCTOR',3,9,42)
        self.assertTrue(report['ready'])
        self.assertNotIn('correct_option_id',json.dumps(report))
        self.assertNotIn('expected_value',json.dumps(report))

    def test_missing_choice_and_numeric_answers_flagged(self):
        e=self.env();e['get_question_options'].return_value=[]
        report=extracted_function('question_readiness',e)('INSTRUCTOR',3,9,42)
        self.assertFalse(report['ready'])
        e=self.env('NUMERICAL');e['get_numeric_rule'].return_value=None
        report=extracted_function('question_readiness',e)('INSTRUCTOR',3,9,42)
        self.assertFalse(report['ready'])

    def test_student_and_unowned_instructor_denied_before_answer_read(self):
        e=self.env();e['question_access_for_instructor'].return_value=False
        fn=extracted_function('question_readiness',e)
        with self.assertRaises(PermissionDeniedError):fn('STUDENT',None,5,42)
        with self.assertRaises(PermissionDeniedError):fn('INSTRUCTOR',3,5,42)
        e['get_question_options'].assert_not_called()
