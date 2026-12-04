"""RC3-A portable resource lifecycle and visibility contracts.
Relational SQL exercised using SQLite dialect substitutions; native Oracle remains separate.
"""
from security_tests.test_rc2c_security import APIRequestFactory, force_authenticate, override_settings, LMSPrincipal
import contextlib, hashlib, re, sqlite3, unittest
from datetime import datetime
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from core.exceptions import PermissionDeniedError, NotFoundError, BusinessRuleError, ValidationError
from learning import rc3a_resources as r, rc3a_delivery as d
from learning.rc3a_views import ResourceLibraryView, ResourceHistoryView, ResourceDownloadView
T=LMSPrincipal(1,'teacher','t@example.invalid','INSTRUCTOR','ACTIVE',instructor_id=1)
S=LMSPrincipal(2,'student','s@example.invalid','STUDENT','ACTIVE',student_id=2)
X=LMSPrincipal(3,'other','x@example.invalid','STUDENT','ACTIVE',student_id=3)
A=LMSPrincipal(4,'admin','a@example.invalid','ADMIN','ACTIVE')

def file(data=b'lesson notes',name='notes.txt'):
    return SimpleUploadedFile(name,data)

class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(override_settings(RC3A_RESOURCE_LIBRARY_ENABLED=True,RC2D_UPLOAD_SCAN_REQUIRED=False,RC2D_UPLOAD_SCANNER=''))
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE COURSE_OFFERING(OFFERING_ID PRIMARY KEY);INSERT INTO COURSE_OFFERING VALUES(10);INSERT INTO COURSE_OFFERING VALUES(20);
        CREATE TABLE RC3A_RESOURCE(RESOURCE_ID PRIMARY KEY,OFFERING_ID,MODULE_ID,TITLE,FOLDER_LABEL,TAG_LABEL,STATUS DEFAULT 'DRAFT',PUBLISH_AT,CURRENT_VERSION DEFAULT 1,CREATED_BY_USER_ID,CREATED_AT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE RC3A_RESOURCE_VERSION(RESOURCE_ID,VERSION_NO,FILE_NAME,BYTE_COUNT,SHA256_HEX,FILE_BYTES,CREATED_BY_USER_ID,CREATED_AT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(RESOURCE_ID,VERSION_NO));''')
        self.seq=0
        def sql(q):return re.sub(r' FETCH FIRST (\d+) ROWS ONLY',r' LIMIT \1',q.replace(' FOR UPDATE','').replace('LOCALTIMESTAMP','CURRENT_TIMESTAMP'))
        def all_rows(q,p=()):return [{k.lower():v for k,v in dict(row).items()} for row in self.db.execute(sql(q),p)]
        def one(q,p=()):
            if 'NEXTVAL' in q:self.seq+=1;return {'n':self.seq}
            result=all_rows(q,p);return result[0] if result else None
        @contextlib.contextmanager
        def tx():
            with self.db:yield
        def access(user,oid,edit=False,**kw):
            if oid!=10 or user is X or (edit and user is not T):raise PermissionDeniedError('Not authorized')
            return oid
        def path(user,oid):return {'modules':[{'module_id':5,'locked':False},{'module_id':6,'locked':True}], 'modules_truncated':False,'lessons_truncated':False}
        self.audit=self.enterContext(patch.object(r,'log_activity'))
        for key,val in [('table',lambda s:s),('fetch_all',all_rows),('fetch_one',one),('execute',lambda q,p:self.db.execute(sql(q),p).rowcount),('scope',access),('oracle_transaction',tx)]:self.enterContext(patch.object(r,key,side_effect=val))
        self.enterContext(patch.object(r.svc,'_module',side_effect=lambda mid:{'offering_id':10 if mid in (5,6) else 20}))
        self.enterContext(patch.object(r.svc,'path',side_effect=path))
    def create(self,**kw):return r.create(T,10,{'title':'Notes','folder_label':'Week 1','tag_label':'SQL',**kw},file())['resource_id']
    def action(self,rid,act,status='DRAFT',version=1,upload=None):return r.change(T,10,rid,{'action':act,'expected_status':status,'expected_version':version},upload)
    def test_disabled_without_candidate(self):
        with override_settings(RC3A_RESOURCE_LIBRARY_ENABLED=False):
            self.assertEqual(r.listing(S,10),{'enabled':False,'items':[],'next_cursor':None});r.fetch_all.assert_not_called()
            with self.assertRaises(BusinessRuleError):self.create()
    def test_roundtrip_and_history(self):
        rid=self.create();self.assertFalse(r.listing(S,10)['items']);self.action(rid,'publish')
        self.assertEqual(r.download(S,10,rid),('notes.txt',b'lesson notes'))
        self.action(rid,'version','PUBLISHED',upload=file(b'updated'))
        self.assertEqual(r.download(S,10,rid)[1],b'updated');self.assertEqual(r.download(T,10,rid,1)[1],b'lesson notes')
        self.assertEqual([v['version_no'] for v in r.history(T,10,rid)],[2,1]);self.assertEqual(self.audit.call_count,3)
    def test_student_cannot_write(self):
        with self.assertRaises(PermissionDeniedError):r.create(S,10,{'title':'bad'},file())
    def test_foreign_module_rejected(self):
        with self.assertRaises(PermissionDeniedError):self.create(module_id=99)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3A_RESOURCE').fetchone()[0],0)
    def test_foreign_course_and_unenrolled(self):
        rid=self.create();self.action(rid,'publish')
        for user,oid in [(S,20),(X,10)]:
            with self.assertRaises(PermissionDeniedError):r.download(user,oid,rid)
    def test_cross_resource_id_query(self):
        self.db.execute("INSERT INTO RC3A_RESOURCE(RESOURCE_ID,OFFERING_ID,TITLE,STATUS) VALUES(99,20,'Foreign','PUBLISHED')")
        self.db.execute("INSERT INTO RC3A_RESOURCE_VERSION VALUES(99,1,'x.txt',1,?,X'78',1,CURRENT_TIMESTAMP)",(hashlib.sha256(b'x').hexdigest(),))
        with self.assertRaises(NotFoundError):r.download(S,10,99)
        with self.assertRaises(NotFoundError):r.history(T,10,99)
    def test_locked_module_denied_list_and_blob(self):
        good=self.create(module_id=5);bad=self.create(module_id=6)
        self.action(good,'publish');self.action(bad,'publish')
        self.assertEqual([x['resource_id'] for x in r.listing(S,10)['items']],[good])
        with self.assertRaises(NotFoundError):r.download(S,10,bad)
    def test_future_release(self):
        rid=self.create(publish_at='2099-01-01T01:00:00');self.action(rid,'publish');self.assertFalse(r.listing(S,10)['items'])
        with self.assertRaises(NotFoundError):r.download(S,10,rid)
    def test_truncated_path_fails_closed_for_module_resources(self):
        rid=self.create(module_id=5);self.action(rid,'publish')
        with patch.object(r.svc,'path',return_value={'modules_truncated':True,'modules':[{'module_id':5}]}):
            with self.assertRaises(NotFoundError):r.download(S,10,rid)
    def test_no_historical_student_access(self):
        rid=self.create();self.action(rid,'publish')
        with self.assertRaises(PermissionDeniedError):r.download(S,10,rid,1)
        with self.assertRaises(PermissionDeniedError):r.history(S,10,rid)
    def test_archive_restore(self):
        rid=self.create();self.action(rid,'publish');self.action(rid,'archive','PUBLISHED')
        with self.assertRaises(NotFoundError):r.download(S,10,rid)
        self.action(rid,'restore','ARCHIVED');self.assertFalse(r.listing(S,10)['items']);self.action(rid,'publish');self.assertTrue(r.listing(S,10)['items'])
    def test_stale_status_and_version(self):
        rid=self.create();self.action(rid,'publish')
        with self.assertRaises(BusinessRuleError):self.action(rid,'archive','DRAFT')
        self.action(rid,'version','PUBLISHED',upload=file(b'v2'))
        with self.assertRaises(BusinessRuleError):self.action(rid,'version','PUBLISHED',upload=file(b'v3'))
        self.assertEqual(len(r.history(T,10,rid)),2)
    def test_integrity_failure(self):
        rid=self.create();self.action(rid,'publish');self.db.execute('UPDATE RC3A_RESOURCE_VERSION SET FILE_BYTES=?',(b'tampered',))
        with self.assertRaises(BusinessRuleError):r.download(S,10,rid)
    def test_quota(self):
        with patch.object(r,'MAX_COURSE_BYTES',5):
            with self.assertRaises(BusinessRuleError):self.create()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3A_RESOURCE').fetchone()[0],0)
    def test_format_rejection(self):
        with self.assertRaises(ValidationError):r.create(T,10,{'title':'notes'},file(b'not a pdf','notes.pdf'))
    def test_pagination_literal_search(self):
        for i in range(27):self.create(title=f'Item {i}')
        first=r.listing(T,10,search='SQL');self.assertEqual(len(first['items']),25);second=r.listing(T,10,after=first['next_cursor']);self.assertEqual(len(second['items']),2)
        self.assertFalse(r.listing(T,10,search="%' OR 1=1")['items'])
    def test_rollback_on_audit_failure(self):
        self.audit.side_effect=RuntimeError('audit error')
        with self.assertRaises(RuntimeError):self.create()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3A_RESOURCE').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3A_RESOURCE_VERSION').fetchone()[0],0)
    def test_actual_view_permission_denies_student_post(self):
        req=APIRequestFactory().post('/',{},format='json');force_authenticate(req,user=S)
        self.assertEqual(ResourceLibraryView.as_view()(req,offering_id=10).status_code,403)
    def test_actual_download_headers(self):
        rid=self.create();self.action(rid,'publish');req=APIRequestFactory().get('/');force_authenticate(req,user=S)
        response=ResourceDownloadView.as_view()(req,offering_id=10,resource_id=rid)
        self.assertEqual(response.content,b'lesson notes');self.assertEqual(response['Content-Type'],'application/octet-stream');self.assertIn('attachment',response['Content-Disposition']);self.assertIn('no-store',response['Cache-Control'])

class DeliveryTests(unittest.TestCase):
    def path(self):return {'modules':[{'module_id':1,'title':'First','status':'PUBLISHED','prerequisite_module_id':None,'lessons':[{'lesson_id':1,'title':'L','body':'Body','resource_path':'secret','completed':True}]},{'module_id':2,'title':'Later','status':'PUBLISHED','prerequisite_module_id':1,'lessons':[{'lesson_id':2,'title':'Locked','body':'secret'}]},{'module_id':3,'title':'Draft','status':'DRAFT','prerequisite_module_id':None,'lessons':[]},{'module_id':4,'title':'Future','status':'PUBLISHED','publish_at':datetime(2099,1,1),'prerequisite_module_id':None,'lessons':[]}], 'modules_truncated':False}
    def test_export_whitelist(self):
        with patch.object(d.svc,'path',return_value=self.path()):result=d.export_template(T,10)
        self.assertEqual(result['modules'][1]['prerequisite_index'],0);self.assertNotIn('resource_path',str(result));self.assertNotIn('lesson_id',str(result));self.assertNotIn('publish_at',str(result))
    def test_new_learner_simulation(self):
        with patch.object(d.svc,'path',return_value=self.path()),patch.object(d,'fetch_one',return_value={'now_at':datetime(2026,12,3)}):result=d.new_learner_preview(T,10)
        self.assertEqual([m['title'] for m in result['modules']],['First','Later']);self.assertTrue(result['modules'][1]['locked']);self.assertEqual(result['modules'][1]['lesson_titles'],[])
    def test_student_denied(self):
        with patch.object(d.svc,'path') as path,self.assertRaises(PermissionDeniedError):d.export_template(S,10)
        path.assert_not_called()
    def test_incomplete_export_denied(self):
        with patch.object(d.svc,'path',return_value={**self.path(),'modules_truncated':True}),self.assertRaises(BusinessRuleError):d.export_template(T,10)
    def test_recheck_publication_state_under_lock(self):
        m={'offering_id':10,'module_id':1,'status':'DRAFT','sort_order':10};changed={**m,'status':'PUBLISHED'}
        with patch.object(d.svc,'_module',side_effect=[m,changed]),patch.object(d.svc,'_offering_access',return_value=10),patch.object(d.svc,'oracle_transaction',contextlib.nullcontext),patch.object(d.svc,'execute') as execute:
            with self.assertRaises(BusinessRuleError):d.svc.update_module(T,1,{'publish_at':'2099-01-01T00:00:00'})
            execute.assert_not_called()

if __name__=='__main__':unittest.main()
