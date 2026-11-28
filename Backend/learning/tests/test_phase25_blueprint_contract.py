"""Phase25 blueprint authorization, schema limits and transaction contracts; no Oracle needed."""
import importlib.util,types,sys,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import nullcontext
ROOT=Path(__file__).resolve().parents[2]
for name in ['core','core.exceptions','database','database.query','database.connection','database.schema','learning']:
    sys.modules.setdefault(name,types.ModuleType(name))
sys.modules['learning'].__path__=[str(ROOT/'learning')]
class ValidationError(Exception):pass
class PermissionDeniedError(Exception):pass
class NotFoundError(Exception):pass
class BusinessRuleError(Exception):pass
for klass in [ValidationError,PermissionDeniedError,NotFoundError,BusinessRuleError]:setattr(sys.modules['core.exceptions'],klass.__name__,klass)
sys.modules['database.query'].fetch_one=lambda *a,**kw:None
sys.modules['database.query'].fetch_all=lambda *a,**kw:[]
sys.modules['database.query'].execute=lambda *a,**kw:1
sys.modules['database.connection'].oracle_transaction=lambda:nullcontext()
sys.modules['database.schema'].object_name=lambda s:s
spec=importlib.util.spec_from_file_location('learning.services',ROOT/'learning'/'services.py')
svc=importlib.util.module_from_spec(spec);sys.modules['learning.services']=svc;spec.loader.exec_module(svc)
spec=importlib.util.spec_from_file_location('learning.blueprints',ROOT/'learning'/'blueprints.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
U=types.SimpleNamespace(role='INSTRUCTOR',user_id=7,instructor_id=22)
BP={'format':'edusphere-learning-blueprint-v1','modules':[
    {'title':'Basics','description':'Intro','outcome_label':'Foundations','prerequisite_index':None,'lessons':[{'title':'One','body':'## Text'}]},
    {'title':'Intermediate','description':'','outcome_label':'','prerequisite_index':0,'lessons':[{'title':'Two','body':'Code'}]}]}

class BlueprintContracts(unittest.TestCase):
    def test_valid_blueprint(self):
        prepared,total=mod.validate_blueprint({'blueprint':BP,'dry_run':True})
        self.assertEqual((len(prepared),total),(2,2))
    def test_reject_extra_and_hidden_fields(self):
        for key in ['student_id','grades','question_bank','resource_path','answers','hidden_tests']:
            altered={'format':BP['format'],'modules':[{'title':'A','lessons':[{'title':'L','body':'B',key:'private'}]}]}
            with self.subTest(key=key),self.assertRaises(ValidationError):mod.validate_blueprint({'blueprint':altered,'dry_run':True})
    def test_require_boolean_dry_run_and_known_format(self):
        for val in ['false',0,None]:
            with self.assertRaises(ValidationError):mod.validate_blueprint({'blueprint':BP,'dry_run':val})
        with self.assertRaises(ValidationError):mod.validate_blueprint({'blueprint':{'format':'other','modules':BP['modules']},'dry_run':True})
    def test_reject_limits_and_bad_prerequisite(self):
        variants=[{'title':'Bad','prerequisite_index':0,'lessons':[]},
            {'title':'Bad','lessons':[{'title':'Repeated','body':''}]*2},
            {'title':'Bad','lessons':[{'title':'ok','body':'x'*4001}]},
            {'title':'Bad','lessons':[{'title':str(i),'body':''} for i in range(51)]}]
        for item in variants:
            with self.subTest(item=item['title'],length=len(item['lessons'])):
                with self.assertRaises(ValidationError):mod.validate_blueprint({'blueprint':{'format':BP['format'],'modules':[item]},'dry_run':True})
    def test_only_assigned_instructors_can_import(self):
        with patch.object(mod,'_offering_access',side_effect=PermissionDeniedError('not assigned')),patch.object(mod,'execute') as writes:
            with self.assertRaises(PermissionDeniedError):mod.import_blueprint(U,1,{'blueprint':BP,'dry_run':True})
            writes.assert_not_called()
        with patch.object(mod,'_offering_access') as access:
            with self.assertRaises(PermissionDeniedError):mod.import_blueprint(types.SimpleNamespace(role='STUDENT'),1,{'blueprint':BP,'dry_run':True})
            access.assert_not_called()
    def test_preflight_cannot_write_or_import_into_nonempty_class(self):
        with patch.object(mod,'_offering_access',return_value=9),patch.object(mod,'fetch_one',return_value={'n':0}),patch.object(mod,'execute') as writes:
            result=mod.import_blueprint(U,9,{'blueprint':BP,'dry_run':True})
            self.assertEqual(result['module_count'],2);writes.assert_not_called()
        with patch.object(mod,'_offering_access',return_value=9),patch.object(mod,'fetch_one',return_value={'n':1}),patch.object(mod,'execute') as writes:
            with self.assertRaises(BusinessRuleError):mod.import_blueprint(U,9,{'blueprint':BP,'dry_run':True})
            writes.assert_not_called()
    def test_commit_uses_transaction_and_only_creates_draft_modules_lessons(self):
        records=iter([{'offering_id':9},{'n':0},{'module_id':71},{'module_id':72}])
        with patch.object(mod,'_offering_access',return_value=9),patch.object(mod,'fetch_one',side_effect=lambda *a,**kw:next(records)),patch.object(mod,'execute') as writes:
            result=mod.import_blueprint(U,9,{'blueprint':BP,'dry_run':False})
            self.assertEqual(result['created_modules'],2);self.assertEqual(result['created_lessons'],2)
            self.assertEqual(writes.call_count,4)
            sql=' '.join(c.args[0] for c in writes.call_args_list)
            self.assertIn("'DRAFT'",sql);self.assertIn('RESOURCE_PATH',sql)
            self.assertNotIn('GRADE',sql.upper());self.assertNotIn('ENROLLMENT',sql.upper());self.assertNotIn('QUIZ',sql.upper())
    def test_commit_existing_modules_blocks_all_writes(self):
        with patch.object(mod,'_offering_access',return_value=9),patch.object(mod,'fetch_one',side_effect=[{'offering_id':9},{'n':1}]),patch.object(mod,'execute') as writes:
            with self.assertRaises(BusinessRuleError):mod.import_blueprint(U,9,{'blueprint':BP,'dry_run':False})
            writes.assert_not_called()

if __name__=='__main__':unittest.main()
