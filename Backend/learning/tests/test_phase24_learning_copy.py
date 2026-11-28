"""Phase24 learning path copy contracts; stubs Oracle and never connects to the DB."""
import importlib.util,types,sys,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import nullcontext
ROOT=Path(__file__).resolve().parents[2]
for name in ['core','core.exceptions','database','database.query','database.connection','database.schema']:
    sys.modules.setdefault(name,types.ModuleType(name))
class ValidationError(Exception):pass
class PermissionDeniedError(Exception):pass
class NotFoundError(Exception):pass
class BusinessRuleError(Exception):pass
for t in (ValidationError,PermissionDeniedError,NotFoundError,BusinessRuleError):setattr(sys.modules['core.exceptions'],t.__name__,t)
sys.modules['database.query'].fetch_one=lambda *a,**kw:None
sys.modules['database.query'].fetch_all=lambda *a,**kw:[]
sys.modules['database.query'].execute=lambda *a,**kw:1
sys.modules['database.connection'].oracle_transaction=lambda:nullcontext()
sys.modules['database.schema'].object_name=lambda x:x
spec=importlib.util.spec_from_file_location('p24_learning_copy',ROOT/'learning'/'services.py')
svc=importlib.util.module_from_spec(spec);spec.loader.exec_module(svc)
U=types.SimpleNamespace(role='INSTRUCTOR',user_id=7,instructor_id=22)

def checkAccess(user,offering,*,edit=False,**kwargs):
    if user.role!='INSTRUCTOR':raise PermissionDeniedError()
    return svc.positive(offering)

class CopyContracts(unittest.TestCase):
    def test_reject_same_or_unauthorized(self):
        with patch.object(svc,'_offering_access',side_effect=checkAccess):
            with self.assertRaises(ValidationError):svc.copy_learning_path(U,3,{'source_offering_id':3})
            with self.assertRaises(PermissionDeniedError):svc.copy_learning_path(types.SimpleNamespace(role='STUDENT'),2,{'source_offering_id':3})
            with self.assertRaises(PermissionDeniedError):svc.copy_learning_path(U,2,{'source_offering_id':3,'dry_run':'true'})
    def test_existing_destination_denied_without_writes(self):
        with patch.object(svc,'_offering_access',side_effect=checkAccess),patch.object(svc,'fetch_one',return_value={'n':1}),patch.object(svc,'execute') as changes:
            with self.assertRaises(BusinessRuleError):svc.copy_learning_path(U,8,{'source_offering_id':7,'dry_run':True})
            changes.assert_not_called()
    def test_preview_does_not_write_anything(self):
        modules=[{'module_id':5,'title':'Basic','description':'','outcome_label':'','prerequisite_module_id':None,'sort_order':10}]
        lessons=[{'module_id':5,'title':'One','body':'Hello','sort_order':10}]
        with patch.object(svc,'_offering_access',side_effect=checkAccess),patch.object(svc,'fetch_one',return_value={'n':0}),patch.object(svc,'fetch_all',side_effect=[modules,lessons]),patch.object(svc,'execute') as changes:
            result=svc.copy_learning_path(U,8,{'source_offering_id':7,'dry_run':True})
            self.assertEqual((result['module_count'],result['lesson_count']),(1,1))
            changes.assert_not_called()
    def test_commit_creates_draft_copies_without_source_links(self):
        modules=[{'module_id':5,'title':'Basic','description':'','outcome_label':'Basics','prerequisite_module_id':None,'sort_order':10}]
        lessons=[{'module_id':5,'title':'One','body':'Hello','sort_order':10}]
        values=iter([{'offering_id':8},{'n':0},{'module_id':71}])
        with patch.object(svc,'_offering_access',side_effect=checkAccess),patch.object(svc,'fetch_one',side_effect=lambda *a,**kw:next(values)),patch.object(svc,'fetch_all',side_effect=[modules,lessons]),patch.object(svc,'execute') as changes:
            result=svc.copy_learning_path(U,8,{'source_offering_id':7})
            self.assertEqual((result['created_modules'],result['created_lessons']),(1,1))
            self.assertEqual(changes.call_count,2)
            sql=' '.join(c.args[0] for c in changes.call_args_list)
            self.assertIn("'DRAFT'",sql)
            self.assertIn('RESOURCE_PATH',sql)
            self.assertNotIn('MARKS',sql)
if __name__=='__main__':unittest.main()
