"""Read-only teaching blueprint tests on actual policy/service function source."""
import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Backend'))
from core.exceptions import BusinessRuleError,PermissionDeniedError

def fn(name,env):
    path=ROOT/'Backend/academic_suite/teaching_blueprint.py'
    tree=ast.parse(path.read_text())
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(path),'exec'),env)
    return env[name]

class BlueprintTests(unittest.TestCase):
    def base(self):
        env={'BusinessRuleError':BusinessRuleError,'PermissionDeniedError':PermissionDeniedError,
             '_offering_access':Mock(return_value=2),
             'fetch_all':Mock(side_effect=[
                 [{'title':'Lab 1','description':'Solve array problem','component_id':None,'component_name':None,'submission_mode':'CODE_ONLY','allow_resubmission':'Y','coding_config':'HIDDEN'}],
                 [{'title':'Midterm','component_id':12,'component_name':'Exam','duration_minutes':60,'max_attempts':1,'answer_key':'PRIVATE'}],
             ]),'t':lambda x:'OWNER.'+x,'MAX_ITEMS':100}
        fn('safe_projection',env);fn('teaching_blueprint',env)
        return env
    def test_role_guard_no_query_for_student_or_admin(self):
        e=self.base()
        for role in ('STUDENT','ADMIN',None):
            with self.assertRaises(PermissionDeniedError): e['teaching_blueprint'](types.SimpleNamespace(role=role),2)
        e['fetch_all'].assert_not_called()
    def test_strict_projection_removes_secrets_and_dates(self):
        e=self.base()
        out=e['teaching_blueprint'](types.SimpleNamespace(role='INSTRUCTOR'),2)
        self.assertEqual(out['schema'],'edusphere-teaching-blueprint-v1')
        self.assertTrue(out['draft_only'])
        self.assertFalse(out['import_supported'])
        text=str(out)
        for forbidden in ('HIDDEN','PRIVATE','answer_key','coding_config\': \'HIDDEN','student_id\':'):
            self.assertNotIn(forbidden,text)
        self.assertEqual(len(out['assignments']),1)
        self.assertEqual(len(out['quizzes']),1)
    def test_oversize_blueprint_fails_closed(self):
        e=self.base()
        with self.assertRaises(BusinessRuleError):e['safe_projection']('ASSIGNMENT',[{}]*101)
        self.assertEqual(e['safe_projection']('ASSIGNMENT',[]),[])
if __name__=='__main__':unittest.main()
