"""Phase24 permission / atomicity tests with dependency stubs; no Oracle/Django connection."""
import importlib.util,sys,types,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import nullcontext
HERE=Path(__file__).resolve().parent
class ValidationError(Exception):pass
class PermissionDeniedError(Exception):pass
class BusinessRuleError(Exception):pass
class NotFoundError(Exception):pass
for name in ['core','core.constants','core.exceptions','database','database.connection','database.query','database.schema','p24_quiz','p24_quiz.repository']:
    sys.modules.setdefault(name,types.ModuleType(name))
class Roles:INSTRUCTOR='INSTRUCTOR';ADMIN='ADMIN'
sys.modules['core.constants'].Roles=Roles
for klass in [ValidationError,PermissionDeniedError,BusinessRuleError,NotFoundError]:setattr(sys.modules['core.exceptions'],klass.__name__,klass)
sys.modules['database.connection'].oracle_transaction=lambda:nullcontext()
sys.modules['database.query'].fetch_one=lambda *a,**kw:{'question_id':1}
sys.modules['database.schema'].object_name=lambda s:s
r=sys.modules['p24_quiz.repository']
r.get_question=lambda *a:{'question_id':1}
r.question_has_attempts=lambda *a:False
r.question_access_for_instructor=lambda *a,**kw:True
r.set_question_topic=lambda *a:1
spec=importlib.util.spec_from_file_location('p24_quiz.bulk_topics',HERE/'bulk_topics.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
U=types.SimpleNamespace(role='INSTRUCTOR',instructor_id=4,user_id=7)

class BulkTopicContracts(unittest.TestCase):
    def test_validate_ids_and_topic_before_writes(self):
        for ids in ([1,1],[True],[],list(range(1,52)),['1 or 1=1'],[0]):
            with self.subTest(ids=ids),self.assertRaises(ValidationError):mod.bulk_topics(U,{'question_ids':ids,'topic':'Algorithms'})
        with self.assertRaises(ValidationError):mod.bulk_topics(U,{'question_ids':[1],'topic':'<script>'})
    def test_role_and_ownership_block_writes(self):
        with self.assertRaises(PermissionDeniedError):mod.bulk_topics(types.SimpleNamespace(role='STUDENT'),{'question_ids':[1],'topic':'Algorithms'})
        with patch.object(mod,'question_access_for_instructor',return_value=False),patch.object(mod,'set_question_topic') as writes:
            with self.assertRaises(PermissionDeniedError):mod.bulk_topics(U,{'question_ids':[1],'topic':'Algorithms','dry_run':True})
            writes.assert_not_called()
    def test_attempts_prevent_edit(self):
        with patch.object(mod,'question_has_attempts',return_value=True),patch.object(mod,'set_question_topic') as writes:
            with self.assertRaises(BusinessRuleError):mod.bulk_topics(U,{'question_ids':[1],'topic':'Algorithms','dry_run':False})
            writes.assert_not_called()
    def test_dry_run_and_commit(self):
        with patch.object(mod,'set_question_topic') as writes:
            result=mod.bulk_topics(U,{'question_ids':[1,2],'topic':'Algorithms','dry_run':True})
            self.assertEqual(result['validated_count'],2)
            writes.assert_not_called()
        with patch.object(mod,'set_question_topic',return_value=1) as writes:
            result=mod.bulk_topics(U,{'question_ids':[1,2],'topic':'Algorithms','dry_run':False})
            self.assertEqual(result['updated_count'],2)
            self.assertEqual(writes.call_count,2)
    def test_commit_failure_is_error_inside_atomic_context(self):
        with patch.object(mod,'set_question_topic',side_effect=[1,0]),patch.object(mod,'oracle_transaction',return_value=nullcontext()):
            with self.assertRaises(BusinessRuleError):mod.bulk_topics(U,{'question_ids':[1,2],'topic':'Algorithms'})
if __name__=='__main__':unittest.main()
