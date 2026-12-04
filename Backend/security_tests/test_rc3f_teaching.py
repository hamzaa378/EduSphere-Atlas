"""RC3-F real exchange and adapted relational tests; no live Oracle writes."""
from security_tests.test_rc2c_security import APIRequestFactory,force_authenticate,LMSPrincipal,override_settings
from unittest import TestCase
from unittest.mock import patch,Mock
from contextlib import contextmanager,ExitStack
import sqlite3,re,io,zipfile,json,xml.etree.ElementTree as ET
from datetime import datetime,timezone
from core.exceptions import ValidationError,PermissionDeniedError,BusinessRuleError,NotFoundError
from teaching import exchange as x,productivity as p,library as lib,views
from administration.services import AdminOfferingService

T=LMSPrincipal(4,'t','t@example.invalid','INSTRUCTOR','ACTIVE',None,4)
T2=LMSPrincipal(5,'t2','t2@example.invalid','INSTRUCTOR','ACTIVE',None,5)
FOREIGN=LMSPrincipal(6,'f','f@example.invalid','INSTRUCTOR','ACTIVE',None,6)
S=LMSPrincipal(1,'s','s@example.invalid','STUDENT','ACTIVE',1)
S2=LMSPrincipal(2,'s2','s2@example.invalid','STUDENT','ACTIVE',2)
A=LMSPrincipal(3,'a','a@example.invalid','ADMIN','ACTIVE')
Q={'question_type':'MCQ_SINGLE','question_text':'2 < 3 & 4 > 1?','options':[{'text':'Yes','correct':True},{'text':'No','correct':False}]}
BLUE={'format':'edusphere-learning-blueprint-v1','modules':[{'title':'Intro','description':'','outcome_label':'','prerequisite_index':None,'lessons':[{'title':'Lesson','body':'<script>alert(1)</script> & text'}]}]}

def event(**kw):return dict(dict(id='ASSIGNMENT:12',title='SQL task',course_code='DB',at='2026-12-05T11:00:00+05:30',all_day=False),**kw)

class ExchangeTests(TestCase):
    def test_qti_roundtrip(self):
        r=x.qti_import(x.qti_export(Q));self.assertEqual(r['questions'][0],dict(Q,topic=''));self.assertTrue(r['draft_only'])
    def test_tf_maps_to_single(self):
        r=x.qti_import(x.qti_export({'question_type':'TRUE_FALSE','question_text':'T?','true_false_correct':'NO'}));self.assertEqual([o['correct'] for o in r['questions'][0]['options']],[False,True])
    def test_qti_multichoice_rejected(self):
        with self.assertRaises(ValidationError):x.qti_export(dict(Q,question_type='MCQ_MULTI'))
    def test_xml_doctype_rejected(self):
        with self.assertRaises(ValidationError):x.qti_import('<!DOCTYPE a [<!ENTITY ext SYSTEM "file:///tmp/x">]><a>&ext;</a>')
    def test_qti_bad_response_rejected(self):
        with self.assertRaises(ValidationError):x.qti_import(x.qti_export(Q).replace('>C1<','>C99<'))
    def test_qti_duplicate_choice(self):
        with self.assertRaises(ValidationError):x.qti_import(x.qti_export(Q).replace('identifier="C2"','identifier="C1"'))
    def test_qti_unknown_scoring(self):
        with self.assertRaises(ValidationError):x.qti_import(x.qti_export(Q).replace(x.MATCH,'https://example.invalid/other'))
    def test_qti_extra_interaction(self):
        with self.assertRaises(ValidationError):x.qti_import(x.qti_export(Q).replace('</ns0:itemBody>','<ns0:choiceInteraction/></ns0:itemBody>'))
    def test_qti_mixed_markup(self):
        with self.assertRaises(ValidationError):x.qti_import(x.qti_export(Q).replace('Yes','<ns0:p>Yes</ns0:p>'))
    def test_qti_xml_size(self):
        with self.assertRaises(ValidationError):x.qti_import('a'*100001)
    def test_cartridge_manifest_and_escaping(self):
        with zipfile.ZipFile(io.BytesIO(x.cartridge(BLUE))) as z:
            self.assertIsNone(z.testzip());self.assertEqual(set(z.namelist()),{'imsmanifest.xml','content/R1_1.html'});m=ET.fromstring(z.read('imsmanifest.xml'))
            self.assertEqual(m.tag,x.tag(x.CC,'manifest'));rr=m.find('.//'+x.tag(x.CC,'resource'));self.assertEqual(rr.attrib['href'],'content/R1_1.html')
            self.assertIn(b'&lt;script&gt;',z.read('content/R1_1.html'));self.assertNotIn(b'<script>',z.read('content/R1_1.html'))
    def test_cartridge_invalid_blueprint(self):
        with self.assertRaises(ValidationError):x.cartridge({'format':'other','modules':[]})
    def test_calendar_offset(self):
        r=x.calendar({'events':[event()]},datetime(2026,12,1,tzinfo=timezone.utc));self.assertIn('DTSTART:20261205T053000Z',r);self.assertNotIn('DTEND:',r)
    def test_calendar_all_day(self):
        r=x.calendar({'events':[event(id='EXAM:2',all_day=True,at='2026-12-05')]});self.assertIn('DTSTART;VALUE=DATE:20261205',r);self.assertIn('DTEND;VALUE=DATE:20261206',r)
    def test_calendar_escape_and_fold(self):
        r=x.calendar({'events':[event(title='Hello\r\nBEGIN:VEVENT;'+('学'*90))]});self.assertEqual(r.count('\r\nBEGIN:VEVENT\r\n'),1);self.assertIn(r'\nBEGIN:VEVENT\;',r.replace('\r\n ',''));self.assertTrue(all(len(s.encode('utf8'))<=75 for s in r.split('\r\n')))
    def test_calendar_partial_refused(self):
        with self.assertRaises(BusinessRuleError):x.calendar({'events':[],'truncated':True})
    def test_calendar_duplicate_id_refused(self):
        with self.assertRaises(BusinessRuleError):x.calendar({'events':[event(),event()]})
    def test_calendar_naive_time_refused(self):
        with self.assertRaises(BusinessRuleError):x.calendar({'events':[event(at='2026-12-05T11:00:00')]})

class Policies(TestCase):
    def test_overview_scope_and_projection(self):
        row=dict(offering_id=7,course_code='DB',course_name='Databases',section_code='A',offering_status='OPEN',secret='drop')
        with patch.object(p,'instructor_offerings',return_value=[row]),patch.object(p,'grading_workload',return_value={'activities':[]}) as w,patch.object(p,'schedule',return_value={'events':[]}):
            r=p.overview(T,'7');self.assertNotIn('secret',r['courses'][0]);w.assert_called_once_with(T,7)
            with self.assertRaises(PermissionDeniedError):p.overview(T,'8')
    def test_overview_student_denied(self):
        with self.assertRaises(PermissionDeniedError):p.overview(S)
    def test_overview_large_scope_no_fanout(self):
        rows=[dict(offering_id=i,course_code='DB',course_name='DB',section_code='A',offering_status='OPEN') for i in range(1,42)]
        with patch.object(p,'instructor_offerings',return_value=rows),patch.object(p,'grading_workload') as w,patch.object(p,'schedule') as s:
            self.assertTrue(p.overview(T)['requires_selection']);w.assert_not_called();s.assert_not_called()
    @override_settings(RC3F_INSTITUTION_NAME='College <A>')
    def test_branding_plain_text(self):self.assertEqual(p.branding(),{'institution_name':'College <A>'})
    @override_settings(RC3F_INSTITUTION_NAME='Bad\nBrand')
    def test_branding_control_rejected(self):self.assertEqual(p.branding(),{'institution_name':''})
    @override_settings(RC3F_OIDC_ISSUER='https://id.example.invalid/issuer',RC3F_OIDC_CLIENT_ID='private-client')
    def test_sso_readiness_no_secrets_or_login(self):
        r=p.sso_readiness(A);self.assertTrue(r['issuer_format_valid']);self.assertTrue(r['client_identifier_configured']);self.assertFalse(r['login_enabled']);self.assertNotIn('private-client',str(r));self.assertNotIn('id.example',str(r))
    @override_settings(RC3F_OIDC_ISSUER='https://user:pass@example.invalid/?q=1')
    def test_sso_bad_issuer(self):self.assertFalse(p.sso_readiness(A)['issuer_format_valid'])
    def test_sso_student_denied(self):
        with self.assertRaises(PermissionDeniedError):p.sso_readiness(S)
    @override_settings(RC3F_TEACHING_LIBRARY_ENABLED=False,RC3F_COURSE_SUPPORT_ENABLED=False)
    def test_flags_fail_closed(self):
        with patch.object(lib,'fetch_one') as f,patch.object(lib,'fetch_all') as a:
            for action in (lambda:lib.list_items(T,7),lambda:lib.support_list(T,7),lambda:lib.assistant_overview(S,7)):
                with self.assertRaises(BusinessRuleError):action()
            f.assert_not_called();a.assert_not_called()
    def test_instructor_replacement_strict_ids(self):
        with patch('administration.services.get_offering_admin',return_value={'offering_id':7}),patch('administration.services.replace_offering_instructors') as r:
            for bad in ([True],['1'],[1,1],[0],list(range(1,52))):
                with self.subTest(bad=bad),self.assertRaises(ValidationError):AdminOfferingService.replace_instructors(3,'ADMIN',7,bad)
            r.assert_not_called()
    def test_instructor_replacement_expected(self):
        with patch('administration.services.get_offering_admin',return_value={'offering_id':7}),patch('administration.services.get_active_instructors_by_ids',return_value=[{'instructor_id':4},{'instructor_id':5}]),patch('administration.services.replace_offering_instructors') as r:
            AdminOfferingService.replace_instructors(3,'ADMIN',7,[5,4],[6]);r.assert_called_once_with(3,7,[4,5],[6])
    def test_actual_drf_boundaries(self):
        factory=APIRequestFactory()
        for cls,method,user,kwargs in [(views.InstructorOverview,'get',S,{}),(views.TeachingLibrary,'get',S,{'offering_id':7}),(views.AssistantOverview,'get',T,{'offering_id':7}),(views.SsoReadiness,'get',T,{})]:
            req=getattr(factory,method)('/');force_authenticate(req,user=user);self.assertEqual(cls.as_view()(req,**kwargs).status_code,403)


class Relational(TestCase):
    def setUp(self):
        flags=override_settings(RC3F_TEACHING_LIBRARY_ENABLED=True,RC3F_COURSE_SUPPORT_ENABLED=True);flags.enable();self.addCleanup(flags.disable)
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE COURSE_OFFERING(OFFERING_ID INT PRIMARY KEY);
        INSERT INTO COURSE_OFFERING VALUES(7);
        CREATE TABLE RC3F_TEACHING_ITEM(OFFERING_ID INT,KIND TEXT,TITLE TEXT,REVISION INT,PAYLOAD TEXT,PAYLOAD_SHA256 TEXT,ACTOR_USER_ID INT,PRIMARY KEY(OFFERING_ID,KIND,TITLE,REVISION));
        CREATE TABLE RC3F_COURSE_SUPPORT(OFFERING_ID INT,STUDENT_ID INT,TUTORIAL_GROUP TEXT,IS_ASSISTANT TEXT,REVISION INT,ACTOR_USER_ID INT,PRIMARY KEY(OFFERING_ID,STUDENT_ID));
        CREATE TABLE EDU18_MODULE(MODULE_ID INT PRIMARY KEY,OFFERING_ID INT,STATUS TEXT,PUBLISH_AT TEXT,UPDATED_AT TEXT);
        INSERT INTO EDU18_MODULE VALUES(1,7,'DRAFT',NULL,'initial'),(2,7,'DRAFT',NULL,'initial'),(3,8,'DRAFT',NULL,'initial'),(4,7,'PUBLISHED',NULL,'initial');
        CREATE TABLE DUAL(dummy TEXT);INSERT INTO DUAL VALUES('X');
        CREATE TABLE ENROLLMENT(OFFERING_ID INT,STUDENT_ID INT,ENROLLMENT_STATUS TEXT);INSERT INTO ENROLLMENT VALUES(7,1,'ENROLLED'),(7,2,'ENROLLED');
        CREATE TABLE STUDENT(STUDENT_ID INT,USER_ID INT,STUDENT_STATUS TEXT);INSERT INTO STUDENT VALUES(1,1,'ACTIVE'),(2,2,'ACTIVE');
        CREATE TABLE LMS_USER(USER_ID INT,ACCOUNT_STATUS TEXT,ROLE TEXT);INSERT INTO LMS_USER VALUES(1,'ACTIVE','STUDENT'),(2,'ACTIVE','STUDENT');''');self.db.commit();self.addCleanup(self.db.close)
        def sql(q):return re.sub(r' FETCH FIRST (\d+) ROWS? ONLY',r' LIMIT \1',q.replace(' FOR UPDATE','').replace('LOCALTIMESTAMP',"'2026-12-04'").replace('SYSTIMESTAMP',"'updated'"))
        def all(q,args=()):return [{k.lower():v for k,v in dict(r).items()} for r in self.db.execute(sql(q),args).fetchall()]
        def one(q,args=()):return next(iter(all(q,args)),None)
        def execute(q,args=()):return self.db.execute(sql(q),args).rowcount
        @contextmanager
        def tx():
            self.db.execute('BEGIN')
            try:yield;self.db.commit()
            except BaseException:self.db.rollback();raise
        def access(user,oid,**kw):
            if oid!=7 or user not in (T,T2,S,S2) or kw.get('edit') and user not in (T,T2):raise PermissionDeniedError('not assigned')
            return oid
        def module(mid,lock=False):return one('SELECT * FROM EDU18_MODULE WHERE MODULE_ID=?',(mid,))
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        for mod in (lib,p):
            for name,value in [('fetch_one',one),('fetch_all',all),('execute',execute),('t',lambda x:x),('oracle_transaction',tx),('log_activity',Mock())]:self.stack.enter_context(patch.object(mod,name,value))
        self.stack.enter_context(patch.object(lib,'_offering_access',access));self.stack.enter_context(patch.object(lib,'export_template',return_value=BLUE));self.stack.enter_context(patch.object(p.learning,'_offering_access',access));self.stack.enter_context(patch.object(p.learning,'_module',module))
    def item(self,rev=0):return {'kind':'LEARNING','title':'DB Template','expected_revision':rev,'selection':{},'confirm':True}
    def grant(self,rev=0,assistant=True,group='T1',sid=1):return {'student_id':sid,'tutorial_group':group,'assistant':assistant,'expected_revision':rev,'confirm':True}
    def batch(self,dry=True,token=None,ids=None):return {'module_ids':ids or [1,2],'publish_at':'2026-12-10T09:00:00','dry_run':dry,'preview_sha256':token}
    def test_library_append_versions_and_co_instructor(self):
        lib.save(T,7,self.item());lib.save(T2,7,self.item(1));self.assertEqual(lib.list_items(T,7)['items'][0]['revision'],2);self.assertEqual(lib.read(T2,7,'LEARNING','DB Template',1)['snapshot'],BLUE)
    def test_library_stale_version(self):
        lib.save(T,7,self.item())
        with self.assertRaises(BusinessRuleError):lib.save(T,7,self.item())
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3F_TEACHING_ITEM').fetchone()[0],1)
    def test_library_foreign_instructor(self):
        lib.save(T,7,self.item())
        with self.assertRaises(PermissionDeniedError):lib.read(FOREIGN,7,'LEARNING','DB Template',1)
    def test_library_student_denied(self):
        with self.assertRaises(PermissionDeniedError):lib.list_items(S,7)
    def test_library_hash_corruption(self):
        lib.save(T,7,self.item());self.db.execute("UPDATE RC3F_TEACHING_ITEM SET PAYLOAD='{}'");self.db.commit()
        with self.assertRaises(BusinessRuleError):lib.read(T,7,'LEARNING','DB Template',1)
    def test_library_transaction_rollback(self):
        with patch.object(lib,'log_activity',side_effect=RuntimeError('audit fail')),self.assertRaises(RuntimeError):lib.save(T,7,self.item())
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3F_TEACHING_ITEM').fetchone()[0],0)
    def test_support_grant_and_revocation(self):
        lib.support_save(T,7,self.grant());r=lib.assistant_overview(S,7);self.assertEqual(r['published_modules'],1);self.assertNotIn('student_id',r)
        lib.support_save(T,7,self.grant(1,False,''))
        with self.assertRaises(PermissionDeniedError):lib.assistant_overview(S,7)
    def test_support_not_transferable(self):
        lib.support_save(T,7,self.grant())
        with self.assertRaises(PermissionDeniedError):lib.assistant_overview(S2,7)
    def test_support_lost_enrollment(self):
        lib.support_save(T,7,self.grant());self.db.execute("UPDATE ENROLLMENT SET ENROLLMENT_STATUS='DROPPED' WHERE STUDENT_ID=1");self.db.commit()
        with self.assertRaises(PermissionDeniedError):lib.assistant_overview(S,7)
    def test_support_stale_revision(self):
        lib.support_save(T,7,self.grant())
        with self.assertRaises(BusinessRuleError):lib.support_save(T2,7,self.grant())
    def test_support_foreign_student(self):
        with self.assertRaises(PermissionDeniedError):lib.support_save(T,7,self.grant(sid=9))
    def test_support_scope_list(self):
        lib.support_save(T,7,self.grant());self.assertTrue(lib.support_list(T2,7)['items'][0]['currently_eligible'])
        with self.assertRaises(PermissionDeniedError):lib.support_list(FOREIGN,7)
    def test_bulk_preview_then_commit(self):
        preview=p.bulk_schedule(T,7,self.batch());self.assertFalse(preview['applied']);self.assertIsNone(self.db.execute('SELECT PUBLISH_AT FROM EDU18_MODULE WHERE MODULE_ID=1').fetchone()[0]);r=p.bulk_schedule(T,7,self.batch(False,preview['preview_sha256']));self.assertTrue(r['applied']);self.assertEqual(self.db.execute("SELECT COUNT(*) FROM EDU18_MODULE WHERE PUBLISH_AT IS NOT NULL AND STATUS='DRAFT'").fetchone()[0],2)
    def test_bulk_foreign_or_published_rejected(self):
        with self.assertRaises(PermissionDeniedError):p.bulk_schedule(T,7,self.batch(ids=[1,3]))
        with self.assertRaises(BusinessRuleError):p.bulk_schedule(T,7,self.batch(ids=[1,4]))
    def test_bulk_stale_preview_rejected(self):
        preview=p.bulk_schedule(T,7,self.batch());self.db.execute("UPDATE EDU18_MODULE SET UPDATED_AT='changed' WHERE MODULE_ID=2");self.db.commit()
        with self.assertRaises(BusinessRuleError):p.bulk_schedule(T,7,self.batch(False,preview['preview_sha256']))
    def test_bulk_other_instructor_token_rejected(self):
        preview=p.bulk_schedule(T,7,self.batch())
        with self.assertRaises(BusinessRuleError):p.bulk_schedule(T2,7,self.batch(False,preview['preview_sha256']))
    def test_bulk_audit_rollback(self):
        preview=p.bulk_schedule(T,7,self.batch())
        with patch.object(p,'log_activity',side_effect=RuntimeError('audit fail')),self.assertRaises(RuntimeError):p.bulk_schedule(T,7,self.batch(False,preview['preview_sha256']))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM EDU18_MODULE WHERE PUBLISH_AT IS NOT NULL').fetchone()[0],0)

class ExtendedExchangeTests(TestCase):
    def test_cartridge_preview_roundtrip(self):
        result=x.cartridge_preview(x.cartridge(BLUE));self.assertEqual(result['blueprint'],BLUE);self.assertTrue(result['draft_only'])
    def test_cartridge_reject_extra_path(self):
        raw=io.BytesIO(x.cartridge(BLUE))
        with zipfile.ZipFile(raw,'a') as z:z.writestr('../other.html','untrusted')
        with self.assertRaises(ValidationError):x.cartridge_preview(raw.getvalue())
    def test_cartridge_reject_active_markup(self):
        raw=io.BytesIO();original=x.cartridge(BLUE)
        with zipfile.ZipFile(io.BytesIO(original)) as source,zipfile.ZipFile(raw,'w') as target:
            for name in source.namelist():target.writestr(name,source.read(name).replace(b'&lt;script&gt;',b'<script>'))
        with self.assertRaises(ValidationError):x.cartridge_preview(raw.getvalue())
    def test_qti_invalid_xml_character(self):
        with self.assertRaises(ValidationError):x.qti_export(dict(Q,question_text='Bad\x00text'))
    def test_config_template_includes_weights_not_marks(self):
        with patch.object(p.learning,'_offering_access',return_value=7),patch.object(p,'fetch_one',return_value={'scheme_id':1,'scheme_name':'Default'}),patch.object(p,'fetch_all',return_value=[{'component_name':'Exam','component_type':'EXAM','weight_percentage':50,'max_marks':100,'student_id':1,'marks_obtained':99}]),patch.object(p,'teaching_blueprint',return_value={'assignments':[]}):
            r=p.config_template(T,7);self.assertEqual(r['components'],[{'component_name':'Exam','component_type':'EXAM','weight_percentage':'50','max_marks':'100'}])
    def test_archive_requires_closed(self):
        with patch.object(lib,'archive_preview',return_value={'status':'OPEN'}),self.assertRaises(BusinessRuleError):lib.source(T,7,'ARCHIVE',{})
    def test_archive_closed_snapshot(self):
        with patch.object(lib,'archive_preview',return_value={'status':'COMPLETED','learning':BLUE}):self.assertEqual(lib.source(T,7,'ARCHIVE',{})['learning'],BLUE)
    def test_question_sharing_requires_creator(self):
        with patch.object(lib,'fetch_one',return_value=None),patch.object(lib,'export_questions') as export,self.assertRaises(PermissionDeniedError):lib.source(T,7,'QUESTIONS',{'question_ids':[1],'confirm':True})
        export.assert_not_called()
