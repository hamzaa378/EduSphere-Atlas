"""Offline tests: grading business rules, atomic instructor workflows and CSV safety."""
import ast
import contextlib
import io
import json
import pathlib
import sys
import unittest
from unittest.mock import Mock

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'Backend'))
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError
from assignments.rubrics import normalize_rubric, grade_rubric, read_rubric, points
from assignments.review_revision import review_revision, require_review_revisions, resulting_revisions
from core.validators import validate_positive_integer

def review_row(sid):
    return {'submission_id':sid,'assignment_id':28,'feedback':'Old'}
def revision(sid):return review_revision(review_row(sid))


class RubricRules(unittest.TestCase):
    def setUp(self):
        self.config={'criteria':[
            {'id':'correctness','name':'Correctness','max_points':7,'description':'Right answer'},
            {'id':'clarity','name':'Clarity','max_points':3,'description':'Good explanation'},
        ]}

    def test_exact_maximum_and_grade_total(self):
        rubric=normalize_rubric(self.config,required_total=10)
        scores,total=grade_rubric(rubric,{'correctness':6.5,'clarity':2.25})
        self.assertEqual((scores,total),({'correctness':6.5,'clarity':2.25},8.75))
        self.assertEqual(read_rubric(json.dumps(rubric)),rubric)

    def test_invalid_config_rejected(self):
        samples=[{'criteria':[]},{'criteria':self.config['criteria']*8},
                 {'criteria':[dict(self.config['criteria'][0],id='X weird')]},
                 {'criteria':[dict(self.config['criteria'][0],max_points=-2)]},
                 {'criteria':[dict(self.config['criteria'][0],max_points='NaN')]},
                 {'criteria':[dict(self.config['criteria'][0],max_points=.0001)]},
                 {'criteria':self.config['criteria'][:1] + [dict(self.config['criteria'][0])]},
                 {'criteria':self.config['criteria'], 'secret_answers':True}]
        for sample in samples:
            with self.subTest(sample=sample),self.assertRaises(ValidationError):
                normalize_rubric(sample)
        with self.assertRaises(ValidationError):normalize_rubric(self.config,required_total=9)

    def test_score_bounds_and_exact_keys(self):
        rubric=normalize_rubric(self.config)
        for scores in [{'correctness':7,'clarity':3,'extra':1},
                       {'correctness':7},
                       {'correctness':8,'clarity':0},
                       {'correctness':'NaN','clarity':0},
                       {'correctness':-1,'clarity':0},
                       {'correctness':2.001,'clarity':2}]:
            with self.subTest(scores=scores),self.assertRaises(ValidationError):
                grade_rubric(rubric,scores)


def workflow(name, env):
    p=ROOT/'Backend/assignments/workflows.py'
    tree=ast.parse(p.read_text())
    clazz=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='AssignmentWorkflow')
    fn=next(x for x in clazz.body if isinstance(x,ast.FunctionDef) and x.name==name)
    ast_fn=ast.fix_missing_locations(ast.FunctionDef(name=name,args=fn.args,body=fn.body,decorator_list=[],returns=fn.returns,type_comment=None))
    exec(compile(ast.Module(body=[ast_fn],type_ignores=[]),str(p),'exec'),env)
    return env[name]


class WorkflowRules(unittest.TestCase):
    def base(self):
        conf=normalize_rubric({'criteria':[{'id':'logic','name':'Logic','max_points':10}]})
        return {'_owned':Mock(return_value={'offering_id':3,'component_id':None,'practice_max_marks':10}),
                '_feedback':lambda f:f if isinstance(f,str) and len(f)<=1000 else (_ for _ in ()).throw(ValidationError('Feedback invalid')),
                '_marks':lambda n,maximum:None if n in (None,'') else (float(n) if 0<=float(n)<=float(maximum) else (_ for _ in ()).throw(ValidationError('Invalid score'))),
                'get_assignment':Mock(return_value={'offering_id':3,'component_id':None,'practice_max_marks':10}),
                'instructor_owns_offering':Mock(return_value=True),
                'student_has_assignment_offering':Mock(return_value=True),
                'fetch_one':Mock(side_effect=[{'assignment_id':28},{'rubric_config':json.dumps(conf)},{'submission_id':23}]),
                'execute':Mock(return_value=1),
                'object_name':lambda n:n,
                'oracle_transaction':contextlib.nullcontext,
                'read_rubric':read_rubric,'grade_rubric':grade_rubric,'json':json,
                'ValidationError':ValidationError,'NotFoundError':NotFoundError,
                'PermissionDeniedError':PermissionDeniedError,
                'get_assignment_submissions':Mock(side_effect=lambda aid,ids=None:[review_row(sid) for sid in ids or []]),
                'review_revision':review_revision,'require_review_revisions':require_review_revisions,'resulting_revisions':resulting_revisions,
                'validate_positive_integer':validate_positive_integer,'normalize_rubric':normalize_rubric,'points':points,
                'record_submission_feedback':Mock(return_value=1),
                'csv':__import__('csv'),'io':io,'_safe_csv_cell':lambda x:'\''+str(x) if str(x).startswith('=') else str(x),
                'AssignmentWorkflow':type('Dummy',(),{})}

    def test_rubric_grade_updates_only_practice_rows(self):
        env=self.base(); fn=workflow('grade',env)
        result=fn(28,23,9,{'logic':8},'Good',revision(23))
        self.assertEqual(result['rubric_total'],8)
        self.assertIs(result['official_marks_updated'],False)
        statement,args=env['execute'].call_args.args
        self.assertIn('PRACTICE_MARKS',statement)
        self.assertNotIn('STUDENT_MARK',statement)
        self.assertEqual(args[3],8)

    def test_graded_rubric_never_updates_official_marks(self):
        env=self.base();env['_owned'].return_value={'offering_id':3,'component_id':8,'official_max_marks':10}
        fn=workflow('grade',env);fn(28,23,9,{'logic':5},'Review',revision(23))
        sql=env['execute'].call_args.args[0]
        self.assertNotIn('PRACTICE_MARKS',sql)
        self.assertNotIn('STUDENT_MARK',sql)

    def test_missing_submission_blocks_grade(self):
        env=self.base();env['fetch_one'].side_effect=[{'assignment_id':28},{'rubric_config':json.dumps(normalize_rubric({'criteria':[{'id':'logic','name':'Logic','max_points':10}]}))},None]
        fn=workflow('grade',env)
        with self.assertRaises(NotFoundError):fn(28,55,9,{'logic':5},'x')
        env['execute'].assert_not_called()

    def test_atomic_bulk_validates_every_row(self):
        env=self.base();env['fetch_one'].side_effect=[{'assignment_id':28},{'rubric_config':None}]
        fn=workflow('bulk_feedback',env)
        out=fn(28,9,[{'submission_id':5,'feedback':'Fine','practice_marks':9,'review_revision':revision(5)},
                     {'submission_id':6,'feedback':'Review','practice_marks':8,'review_revision':revision(6)}])
        self.assertEqual(out,{'updated':2,'official_marks_updated':False,'review_revisions':{'5':revision(5),'6':revision(6)}})
        self.assertEqual(env['record_submission_feedback'].call_count,2)
        env=self.base();fn=workflow('bulk_feedback',env)
        with self.assertRaises(ValidationError):fn(28,9,[{'submission_id':5,'feedback':'One'}, {'submission_id':5,'feedback':'Two'}])
        env['record_submission_feedback'].assert_not_called()

    def test_official_assignment_rejects_bulk_scores(self):
        env=self.base();env['_owned'].return_value={'offering_id':3,'component_id':3}
        fn=workflow('bulk_feedback',env)
        with self.assertRaises(ValidationError):fn(28,9,[{'submission_id':8,'feedback':'Okay','practice_marks':5}])
        env['record_submission_feedback'].assert_not_called()

    def test_rubric_prevents_unstructured_bulk_points(self):
        env=self.base();fn=workflow('bulk_feedback',env)
        with self.assertRaises(ValidationError):fn(28,9,[{'submission_id':8,'feedback':'Okay','practice_marks':5}])
        env['record_submission_feedback'].assert_not_called()

    def test_instructor_csv_protects_formulas(self):
        env=self.base();env['get_assignment_submissions'].side_effect=None;env['get_assignment_submissions'].return_value=[{
            'submission_id':26,'student_id':7,'submission_version':1,
            'submitted_at':'2026-11-03','practice_marks':5,
            'feedback':'=HYPERLINK("https://example.com")','rubric_total':None}]
        fn=workflow('review_csv',env);output=fn(28,9)
        self.assertIn("'=HYPERLINK",output)
        self.assertEqual(list(__import__('csv').DictReader(io.StringIO(output)))[0]['submission_id'],'26')

    def test_save_rubric_rejects_changes_after_submission(self):
        env=self.base();env['normalize_rubric']=normalize_rubric
        env['assignment_has_submissions']=Mock(return_value=True)
        env['get_component']=Mock(return_value={'max_marks':10})
        fn=workflow('save_rubric',env)
        with self.assertRaises(ValidationError):fn(28,9,{'criteria':[{'id':'logic','name':'Logic','max_points':10}]})
        env['execute'].assert_not_called()
        env['assignment_has_submissions'].return_value=False
        out=fn(28,9,{'criteria':[{'id':'logic','name':'Logic','max_points':10}]})
        self.assertEqual(out['rubric']['max_points'],10)
        self.assertIn('RUBRIC_CONFIG',env['execute'].call_args.args[0])

    def test_csv_import_accepts_round_trip_export_columns_and_rejects_bad_rows(self):
        env=self.base();env['AssignmentWorkflow']=type('Dummy',(),{'bulk_feedback':Mock(return_value={'updated':1})})
        fn=workflow('import_csv',env)
        csv_text='submission_id,student_id,submission_version,submitted_at,practice_marks,feedback,rubric_total,review_revision\n26,7,1,2026-11-03,7.5,Well done,,'+revision(26)+'\n'
        self.assertEqual(fn(28,9,csv_text),{'updated':1})
        passed=env['AssignmentWorkflow'].bulk_feedback.call_args.args[2]
        self.assertEqual(passed,[{'submission_id':'26','feedback':'Well done','practice_marks':'7.5','review_revision':revision(26)}])
        with self.assertRaises(ValidationError):fn(28,9,'submission_id,feedback,answer_key\n1,x,secret')
        with self.assertRaises(ValidationError):fn(28,9,'submission_id,feedback\n1,x,unexpected')

    def test_bulk_failure_is_transactional(self):
        env=self.base();env['fetch_one'].side_effect=[{'assignment_id':28},{'rubric_config':None}]
        history=[]
        @contextlib.contextmanager
        def transaction():
            try:
                yield
                history.append('COMMIT')
            except Exception:
                history.append('ROLLBACK')
                raise
        env['oracle_transaction']=transaction
        env['record_submission_feedback'].side_effect=[1,0]
        fn=workflow('bulk_feedback',env)
        with self.assertRaises(ValidationError):fn(28,9,[{'submission_id':1,'feedback':'first','review_revision':revision(1)},{'submission_id':2,'feedback':'second','review_revision':revision(2)}])
        self.assertEqual(history,['ROLLBACK'])

    def test_student_cannot_see_other_course_rubric(self):
        env=self.base();env['student_has_assignment_offering'].return_value=False
        fn=workflow('rubric',env)
        with self.assertRaises(PermissionDeniedError):fn(28,'STUDENT',12,None)
        env['fetch_one'].assert_not_called()


if __name__ == '__main__':unittest.main()
