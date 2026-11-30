"""Portable discussion paging and moderation contracts using database doubles."""
from test_phase15_contracts import svc, User, ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
import unittest
from unittest.mock import patch
from contextlib import contextmanager

class DiscussionTests(unittest.TestCase):
    def setUp(self):
        self.user=User('STUDENT',student_id=4)

    def test_topics_are_root_first_and_have_independent_reply_counts(self):
        rows=[{'post_id':n,'reply_count':500 if n==51 else 0} for n in range(51,0,-1)]
        with patch.object(svc,'offering_access') as access, patch.object(svc,'fetch_all',return_value=rows) as query:
            result=svc.topic_page(self.user,82)
        access.assert_called_once_with(self.user,82)
        self.assertEqual(len(result['topics']),50)
        self.assertEqual(result['next_before'],2)
        self.assertEqual(result['topics'][0]['reply_count'],500)
        self.assertIn('p.PARENT_POST_ID IS NULL',query.call_args.args[0])
        self.assertIn('r.OFFERING_ID=p.OFFERING_ID',query.call_args.args[0])
        self.assertEqual(query.call_args.args[1],(82,))

    def test_older_topic_cursor_is_bound(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',return_value=[{'post_id':1}]) as query:
            self.assertIsNone(svc.topic_page(self.user,82,'2')['next_before'])
        self.assertIn('p.POST_ID < ?',query.call_args.args[0])
        self.assertEqual(query.call_args.args[1],(82,2))

    def test_invalid_cursor_rejected(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all') as query:
            for cursor in ('0','1 or 1=1',True,''):
                with self.assertRaises(ValidationError):svc.topic_page(self.user,82,cursor)
            query.assert_not_called()

    def test_overview_does_not_return_orphan_reply_query(self):
        roots=[{'post_id':90},{'post_id':80}]
        replies=[{'post_id':91,'parent_post_id':90}]
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',side_effect=[roots,replies]) as query:
            result=svc.post_overview(self.user,82)
        self.assertEqual(result['posts'],roots+replies)
        self.assertEqual(query.call_args.args[1],(82,90,80))
        self.assertIn('p.PARENT_POST_ID IN (?,?)',query.call_args.args[0])

    def test_no_root_skips_reply_fetch(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',return_value=[]) as query:
            self.assertEqual(svc.post_overview(self.user,82),{'posts':[],'next_topic_before':None})
        self.assertEqual(query.call_count,1)

    def test_unauthorized_class_stops_before_post_reads(self):
        with patch.object(svc,'offering_access',side_effect=PermissionDeniedError),patch.object(svc,'fetch_one') as one,patch.object(svc,'fetch_all') as all_rows:
            with self.assertRaises(PermissionDeniedError):svc.thread_page(self.user,82,9)
            with self.assertRaises(PermissionDeniedError):svc.topic_page(self.user,82)
        one.assert_not_called();all_rows.assert_not_called()

    def test_thread_requires_root_in_same_class(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_one',return_value=None) as one,patch.object(svc,'fetch_all') as rows:
            with self.assertRaises(NotFoundError):svc.thread_page(self.user,82,9)
        self.assertEqual(one.call_args.args[1],(82,9))
        self.assertIn('PARENT_POST_ID IS NULL',one.call_args.args[0]);rows.assert_not_called()

    def test_thread_page_keeps_reply_scope_and_cursor(self):
        rows=[{'post_id':n} for n in range(11,62)]
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_one',return_value={'post_id':9}),patch.object(svc,'fetch_all',return_value=rows) as query:
            result=svc.thread_page(self.user,82,9,'10')
        self.assertEqual(len(result['replies']),50);self.assertEqual(result['next_after'],60)
        self.assertEqual(query.call_args.args[1],(82,9,10))
        self.assertIn('p.POST_ID > ?',query.call_args.args[0]);self.assertIn('ORDER BY p.POST_ID ASC',query.call_args.args[0])

    def test_locked_reply_transaction_rejects_insert(self):
        events=[]
        @contextmanager
        def tx():
            events.append('begin')
            try:yield
            except Exception:events.append('rollback');raise
        def root(sql,params):
            self.assertIn('FOR UPDATE',sql);self.assertEqual(events,['begin'])
            return {'parent_post_id':None,'post_kind':'QNA','post_status':'LOCKED'}
        with patch.object(svc,'offering_access'),patch.object(svc,'oracle_transaction',tx),patch.object(svc,'fetch_one',side_effect=root),patch.object(svc,'execute') as execute:
            with self.assertRaises(BusinessRuleError):svc.create_post(self.user,82,{'parent_post_id':9,'body':'Answer'})
        self.assertEqual(events,['begin','rollback']);execute.assert_not_called()

    def test_reply_inherits_topic_type(self):
        root={'parent_post_id':None,'post_kind':'QNA','post_status':'OPEN'}
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_one',side_effect=[root,{'n':1}]),patch.object(svc,'execute') as execute:
            svc.create_post(self.user,82,{'parent_post_id':9,'body':'Answer','post_kind':'DISCUSSION'})
        self.assertEqual(execute.call_args.args[1],(82,23,9,'QNA',None,'Answer'))

    def test_empty_parent_creates_root_with_null_parent(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_one',return_value={'n':0}),patch.object(svc,'execute') as execute:
            svc.create_post(self.user,82,{'parent_post_id':'','title':'Question','body':'Body','post_kind':'QNA'})
        self.assertEqual(execute.call_args.args[1],(82,23,None,'QNA','Question','Body'))

    def test_archived_team_rejected_under_lock(self):
        with patch.object(svc,'fetch_one',return_value={'team_status':'ARCHIVED'}) as query,patch.object(svc,'team_access') as access:
            with self.assertRaises(BusinessRuleError):svc.lock_open_team(self.user,9)
        self.assertIn('FOR UPDATE',query.call_args.args[0]);access.assert_not_called()

    def test_membership_rechecked_under_lock(self):
        with patch.object(svc,'fetch_one',return_value={'team_status':'OPEN'}),patch.object(svc,'team_access',side_effect=PermissionDeniedError) as access:
            with self.assertRaises(PermissionDeniedError):svc.lock_open_team(self.user,9)
        access.assert_called_once_with(self.user,9,write=True,staff=False)

if __name__=='__main__':unittest.main()
