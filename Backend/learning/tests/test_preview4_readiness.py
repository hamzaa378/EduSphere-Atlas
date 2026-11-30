from datetime import datetime
from unittest import TestCase
from unittest.mock import patch
from learning.readiness import locked_modules, summarize_path
# Use the same test fixture and isolated service import as the existing gate.
from test_phase18_learning_contracts import svc, STUDENT, TEACHER


def module(mid, parent=None, done=False, **kw):
    return dict(module_id=mid, prerequisite_module_id=parent, title=f'Module {mid}', status='PUBLISHED', outcome_label='Learn', lessons=[dict(lesson_id=mid,completed=done,body='Secret',resource_path='/private')], **kw)


class Preview4Readiness(TestCase):
    def test_transitive_relock_after_ancestor_uncompleted(self):
        rows=[module(3,2,True),module(2,1,True),module(1,None,False)]
        self.assertEqual(locked_modules(rows),{2,3})
        rows[-1]['lessons'][0]['completed']=True
        self.assertEqual(locked_modules(rows),set())

    def test_cycles_and_missing_fail_closed(self):
        self.assertEqual(locked_modules([module(1,2,True),module(2,1,True),module(3,9,True),module(4,3,True)]),{1,2,3,4})

    def test_empty_prerequisite(self):
        first=module(1,None,True);first['lessons']=[]
        self.assertEqual(locked_modules([first,module(2,1,True)]),{2})

    def test_path_redacts_transitive_content(self):
        modules=[module(1),module(2,1),module(3,2)]
        lessons=[dict(lesson_id=i,module_id=i,body='secret',resource_path='/secret') for i in (1,2,3)]
        with patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',side_effect=[modules,lessons,[{'lesson_id':2}]]):
            result=svc.path(STUDENT,12)
        self.assertTrue(result['modules'][2]['locked'])
        self.assertEqual(result['modules'][2]['lessons'][0]['body'],'')
        self.assertEqual(result['modules'][2]['lessons'][0]['resource_path'],'')

    def test_staff_report_whitelists_and_counts(self):
        first=module(1,publish_at='2099-01-01T00:00:00'); second=module(2,99)
        second.update(status='DRAFT',outcome_label='',lessons=[{'body':'','resource_path':''}])
        report=summarize_path({'offering_id':12,'modules':[first,second]},datetime(2026,1,1))
        self.assertEqual(report['totals'],dict(modules=2,published=1,drafts=1,scheduled=1,lessons=2,modules_needing_review=1))
        self.assertEqual(len(report['modules'][1]['issues']),3)
        self.assertNotIn('Secret',str(report));self.assertNotIn('/private',str(report))

    def test_empty_report(self):
        self.assertEqual(summarize_path({'offering_id':12,'modules':[]})['totals']['modules'],0)

    def test_student_denied_without_path_access(self):
        with patch.object(svc,'path') as path:
            with self.assertRaises(svc.PermissionDeniedError):svc.delivery_readiness(STUDENT,12)
            path.assert_not_called()

    def test_staff_scope_delegated_to_path(self):
        with patch.object(svc,'path',side_effect=svc.PermissionDeniedError('unassigned')) as path:
            with self.assertRaises(svc.PermissionDeniedError):svc.delivery_readiness(TEACHER,12)
            path.assert_called_once_with(TEACHER,12)
