"""Phase 4 read-only recommendations: role isolation and no answer leaks."""
import ast
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

SOURCE = Path(__file__).resolve().parents[1] / 'services.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))

class PermissionDeniedError(Exception): pass
class ValidationError(Exception): pass


def fixture():
    names = {node.name: node for node in TREE.body if isinstance(node, ast.FunctionDef)}
    env = {'PermissionDeniedError': PermissionDeniedError, 'ValidationError': ValidationError,
           'MAX_RECOMMENDED_COURSES': 12, 'MAX_RECOMMENDATIONS': 12,
           'object_name': lambda name: 'OWNER.'+name, 'fetch_all': Mock(),
           'settings': SimpleNamespace(), '_course_ids': Mock(return_value=[3]), '_iso': lambda dt: dt.isoformat() if dt else None}
    exec(compile(ast.Module(body=[names['_positive_id'], names['_ranked_course_rows'], names['practice_recommendations']], type_ignores=[]), str(SOURCE), 'exec'), env)
    return env


class RecommendationsTests(TestCase):
    def principal(self, role='STUDENT', student_id=19):
        return SimpleNamespace(role=role, student_id=student_id)

    def test_nonstudent_rejected_before_queries(self):
        env=fixture()
        for role in ('ADMIN','INSTRUCTOR','UNKNOWN'):
            with self.subTest(role=role), self.assertRaises(PermissionDeniedError):
                env['practice_recommendations'](self.principal(role))
        env['fetch_all'].assert_not_called()
        env['_course_ids'].assert_not_called()

    def test_student_scoped_to_own_id_and_authorized_offering(self):
        env=fixture()
        env['fetch_all'].side_effect=[
            [{'offering_id':3,'course_rank':1,'quiz_id':165, 'quiz_title':'Practice quiz','max_attempts':3,'completed':0,
              'started':0,'course_code':'CS101','close_at':None}],
            [{'offering_id':3,'course_rank':1,'assignment_id':28,'assignment_title':'Practice assignment',
              'submissions':0,'due_date':datetime(2026,11,10,14), 'course_code':'CS101'}],
        ]
        result=env['practice_recommendations'](self.principal(),3)
        self.assertEqual([i['type'] for i in result['recommendations']],['QUIZ','ASSIGNMENT'])
        self.assertEqual(env['_course_ids'].call_args.args[1],3)
        self.assertEqual(env['fetch_all'].call_args_list[0].args[1],(19,19,3))
        self.assertEqual(env['fetch_all'].call_args_list[1].args[1],(19,3))
        self.assertIn('q.COMPONENT_ID IS NULL',env['fetch_all'].call_args_list[0].args[0])
        self.assertIn('a.COMPONENT_ID IS NULL',env['fetch_all'].call_args_list[1].args[0])
        for record in result['recommendations']:
            self.assertFalse(set(record)&{'correct_answer','test_cases','grading_config','mark','student_id','source_code'})
            self.assertEqual(record['offering_id'],3)

    def test_completed_activities_omitted(self):
        env=fixture()
        env['fetch_all'].side_effect=[
            [{'offering_id':3,'course_rank':1,'quiz_id':1,'quiz_title':'Done','max_attempts':3,'completed':3,'started':0,'course_code':'CS','close_at':None}],
            [{'offering_id':3,'course_rank':1,'assignment_id':1,'assignment_title':'Done','submissions':1,'course_code':'CS','due_date':None}],
        ]
        self.assertEqual(env['practice_recommendations'](self.principal())['recommendations'],[])

    def test_resume_and_optional_retry_are_distinct(self):
        env=fixture()
        env['fetch_all'].side_effect=[
            [{'offering_id':3,'course_rank':1,'quiz_id':1,'quiz_title':'Started','max_attempts':3,'completed':0,'started':1,'course_code':'CS','close_at':None},
             {'offering_id':3,'course_rank':2,'quiz_id':2,'quiz_title':'Retake','max_attempts':3,'completed':1,'started':0,'course_code':'CS','close_at':None}],
            [],
        ]
        result=env['practice_recommendations'](self.principal())['recommendations']
        self.assertEqual([x['reason'] for x in result],['Resume your pending practice quiz','Optional practice retake'])

    def test_bounded_courses_and_results(self):
        env=fixture(); env['_course_ids'].return_value=list(range(1,30))
        env['fetch_all'].side_effect=lambda sql,params: ([{'offering_id':i,'course_rank':1,'quiz_id':i,'quiz_title':'Q','max_attempts':3,
              'completed':0,'started':0,'course_code':'CS','close_at':None} for i in range(1,13)] if 'FROM OWNER.QUIZ q' in sql else [])
        result=env['practice_recommendations'](self.principal())
        self.assertEqual(len(result['recommendations']),12)
        self.assertEqual(env['fetch_all'].call_count,2)
