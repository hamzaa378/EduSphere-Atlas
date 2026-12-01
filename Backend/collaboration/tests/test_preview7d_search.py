from unittest import TestCase
from unittest.mock import patch
from test_phase15_contracts import svc, User, ValidationError, PermissionDeniedError

class CourseSearch(TestCase):
    def setUp(self): self.user=User('STUDENT',student_id=4)
    def test_scope_and_literal_search(self):
        term="a_%' OR 1=1"
        with patch.object(svc,'offering_access') as access,patch.object(svc,'fetch_all',return_value=[]) as query:
            self.assertEqual(svc.search_topics(self.user,82,query=term),{'topics':[],'next_cursor':None})
        access.assert_called_once_with(self.user,82)
        sql,params=query.call_args.args
        self.assertNotIn(term,sql);self.assertEqual(params,(82,*([term]*5)))
        self.assertIn('r.OFFERING_ID=p.OFFERING_ID AND r.PARENT_POST_ID=p.POST_ID',sql)
        self.assertIn('INSTR(LOWER(ru.USERNAME)',sql);self.assertIn('p.PARENT_POST_ID IS NULL',sql)
    def test_authorization_before_reads(self):
        with patch.object(svc,'offering_access',side_effect=PermissionDeniedError),patch.object(svc,'fetch_all') as query:
            with self.assertRaises(PermissionDeniedError):svc.search_topics(self.user,82,query='x')
            query.assert_not_called()
    def test_filters_and_unanswered(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',return_value=[]) as query:
            svc.search_topics(self.user,82,kind='QNA',status='OPEN',unanswered=True)
        sql,params=query.call_args.args
        self.assertEqual(params,(82,'QNA','OPEN'));self.assertIn('NOT EXISTS',sql);self.assertIn("p.POST_STATUS='OPEN'",sql)
    def test_cursor_descending(self):
        rows=[{'post_id':i} for i in range(100,49,-1)]
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',return_value=rows) as query:
            result=svc.search_topics(self.user,82,cursor='101')
        self.assertEqual(len(result['topics']),50);self.assertEqual(result['next_cursor'],51)
        self.assertIn('p.POST_ID < ?',query.call_args.args[0]);self.assertEqual(query.call_args.args[1],(82,101))
    def test_cursor_ascending(self):
        rows=[{'post_id':i} for i in range(2,53)]
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',return_value=rows) as query:
            result=svc.search_topics(self.user,82,order='oldest',cursor='1')
        self.assertEqual(result['next_cursor'],51);self.assertIn('p.POST_ID > ?',query.call_args.args[0]);self.assertIn('ORDER BY p.POST_ID ASC',query.call_args.args[0])
    def test_exact_page_no_overflow(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',return_value=[{'post_id':i} for i in range(50,0,-1)]):
            self.assertIsNone(svc.search_topics(self.user,82)['next_cursor'])
    def test_invalid_parameters_no_query(self):
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all') as query:
            for kw in ({'query':'x'*161},{'query':'a\nb'},{'query':None},{'kind':'OTHER'},{'status':'bad'},{'order':'DESC; DROP'},{'unanswered':'1'},{'cursor':'0'},{'cursor':True}):
                with self.subTest(kw=kw),self.assertRaises(ValidationError):svc.search_topics(self.user,82,**kw)
            query.assert_not_called()

class SearchSqlSemantics(TestCase):
    """Execute the query against a local fixture, replacing only Oracle row limiting syntax."""
    def setUp(self):
        import sqlite3
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE LMS_USER(USER_ID INTEGER, USERNAME TEXT);
        CREATE TABLE EDU15_POST(POST_ID INTEGER, OFFERING_ID INTEGER, AUTHOR_USER_ID INTEGER, PARENT_POST_ID INTEGER, POST_KIND TEXT, TITLE TEXT, BODY TEXT, POST_STATUS TEXT, CREATED_AT TEXT);
        INSERT INTO LMS_USER VALUES(1,'Teacher'),(2,'Student Alice');
        INSERT INTO EDU15_POST VALUES
        (1,82,1,NULL,'QNA','Old topic','Older message','OPEN','2026-01-01'),
        (2,82,1,NULL,'QNA','Unanswered','100% complete','OPEN','2026-01-01'),
        (3,82,1,NULL,'DISCUSSION','Another topic','100x complete','RESOLVED','2026-01-01'),
        (4,82,2,1,'QNA',NULL,'special phrase','OPEN','2026-02-01'),
        (5,99,2,2,'QNA',NULL,'foreign phrase','OPEN','2026-02-01'),
        (6,99,1,NULL,'QNA','Foreign topic','special phrase','OPEN','2026-02-01');''')
    def run_search(self,**kw):
        def fetch(sql,params):return [{k.lower():x[k] for k in x.keys()} for x in self.db.execute(sql.replace('FETCH FIRST 51 ROWS ONLY','LIMIT 51'),params)]
        with patch.object(svc,'offering_access'),patch.object(svc,'fetch_all',side_effect=fetch):
            return svc.search_topics(User('STUDENT',student_id=4),82,**kw)['topics']
    def test_match_unloaded_reply_and_author_but_not_other_class(self):
        for term in ('special PHRASE','student alice'):
            with self.subTest(term=term):self.assertEqual([x['post_id'] for x in self.run_search(query=term)],[1])
        self.assertEqual(self.run_search(query='foreign phrase'),[])
    def test_literal_wildcards_and_authoritative_reply_count(self):
        rows=self.run_search(query='100%');self.assertEqual([x['post_id'] for x in rows],[2]);self.assertEqual(rows[0]['reply_count'],0)
        self.assertEqual([x['post_id'] for x in self.run_search(unanswered=True)],[2])
    def test_keyset_and_filters(self):
        self.assertEqual([x['post_id'] for x in self.run_search(order='oldest',cursor=1,kind='QNA')],[2])
        self.assertEqual([x['post_id'] for x in self.run_search(cursor=3,status='OPEN')],[2,1])
