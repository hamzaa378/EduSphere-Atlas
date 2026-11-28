"""Instructor-only, no-write numeric question variant previews."""
import unittest
import ast
from pathlib import Path
from unittest.mock import Mock
from test_phase7_variants_and_debug import CONFIG,TEXT
from quiz.variants import validate_variant_config,build_variant
from core.exceptions import ValidationError,NotFoundError,PermissionDeniedError

class PreviewTests(unittest.TestCase):
    def _build(self, role='INSTRUCTOR', permitted=True):
        required=Mock()
        question=Mock(return_value={'question_type':'NUMERICAL','question_text':TEXT})
        owns=Mock(return_value=permitted)
        env={'require_role':required,'Roles':type('Roles',(),{'INSTRUCTOR':'INSTRUCTOR','ADMIN':'ADMIN'}),
             'validate_positive_integer':Mock(), 'get_question':question,
             'question_access_for_instructor':owns,
             'ValidationError':ValidationError,'NotFoundError':NotFoundError,
             'PermissionDeniedError':PermissionDeniedError,
             'validate_variant_config':validate_variant_config, 'build_variant':build_variant}
        source=Path(__file__).resolve().parents[1]/'services.py'
        module=ast.parse(source.read_text())
        klass=next(node for node in module.body if isinstance(node,ast.ClassDef) and node.name=='QuizService')
        method=next(node for node in klass.body if isinstance(node,ast.FunctionDef) and node.name=='preview_numeric_variants')
        method.decorator_list=[]
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(source),'exec'),env)
        return env['preview_numeric_variants'],required,owns

    def test_instructor_preview_is_ephemeral_and_returns_limited_examples(self):
        fn,require,owns=self._build()
        res=fn('INSTRUCTOR',42,9,10,CONFIG)
        self.assertEqual(len(res['previews']),3)
        self.assertEqual(res['question_id'],42)
        self.assertTrue(all('expected_value' in r and '{{' not in r['question_text'] for r in res['previews']))
        owns.assert_called_once_with(42,9,10,edit=False)
        require.assert_called_once()

    def test_unowned_question_is_denied(self):
        fn,*_=self._build(permitted=False)
        with self.assertRaises(PermissionDeniedError):fn('INSTRUCTOR',42,9,10,CONFIG)

    def test_bad_preview_count_is_denied(self):
        fn,*_=self._build()
        for value in (0,6,True,3.5):
            with self.subTest(value=value),self.assertRaises(ValidationError):
                fn('INSTRUCTOR',42,9,10,CONFIG,value)

if __name__=='__main__':unittest.main()
