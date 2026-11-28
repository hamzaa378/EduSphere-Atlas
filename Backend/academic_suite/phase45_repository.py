"""Oracle adapter. All identifiers from fixed source constants; all values bound."""
from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all,execute
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import BusinessRuleError
from academics.registration_eligibility import ident
from .phase45_policy import date_value

TABLES={'program':('EDU45_PROGRAM_PLAN','PROGRAM_ID'),'offering':('EDU45_OFFERING_PLAN','OFFERING_ID')}
def enabled():return bool(getattr(settings,'EDU45_ACADEMIC_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Academic plans and research require verified Migration 28 and explicit activation.')

def one(sql,args):
    if execute(sql,args)!=1:raise BusinessRuleError('Academic record changed. Reload.')

class OracleAcademic:
    transaction=staticmethod(oracle_transaction)
    audit=staticmethod(log_activity)
    def context(self,kind,key,lock=False):
        if kind=='program':return fetch_one(f'SELECT PROGRAM_ID FROM {t("PROGRAM")} WHERE PROGRAM_ID=?'+(' FOR UPDATE' if lock else ''),(key,))
        query=f'SELECT c.PROGRAM_ID FROM {t("COURSE_OFFERING")} o JOIN {t("COURSE")} c ON c.COURSE_ID=o.COURSE_ID WHERE o.OFFERING_ID=?'
        row=fetch_one(query,(key,))
        if row and lock:
            fetch_one(f'SELECT PROGRAM_ID FROM {t("PROGRAM")} WHERE PROGRAM_ID=? FOR UPDATE',(int(row['program_id']),))
            fetch_one(f'SELECT OFFERING_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(key,))
            if fetch_one(query,(key,))!=row:raise BusinessRuleError('Offering context changed.')
        return row
    def plan(self,kind,key):
        table,pk=TABLES[kind];extra=',PROGRAM_REVISION,PROGRAM_ID' if kind=='offering' else ''
        return fetch_one(f'SELECT REVISION,PLAN_JSON{extra} FROM {t(table)} WHERE {pk}=?',(key,))
    def components(self,key):
        rows=fetch_all(f'SELECT ac.COMPONENT_ID FROM {t("ASSESSMENT_COMPONENT")} ac JOIN {t("GRADING_SCHEME")} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE gs.OFFERING_ID=? ORDER BY ac.COMPONENT_ID FETCH FIRST 201 ROWS ONLY',(key,))
        if len(rows)>200:raise BusinessRuleError('Too many components.')
        return [int(r['component_id']) for r in rows]
    def save_plan(self,kind,key,body,current,pr,pid):
        table,pk=TABLES[kind];extra=kind=='offering'
        if current==0:
            one(f'INSERT INTO {t(table)} ({pk},REVISION,PLAN_JSON'+(',PROGRAM_REVISION,PROGRAM_ID' if extra else '')+') VALUES (?,1,?'+(',?,?' if extra else '')+')',(key,body,pr,pid) if extra else (key,body))
        else:
            one(f'UPDATE {t(table)} SET REVISION=REVISION+1, PLAN_JSON=?'+(',PROGRAM_REVISION=?,PROGRAM_ID=?' if extra else '')+f' WHERE {pk}=? AND REVISION=?',(body,pr,pid,key,current) if extra else (body,key,current))
    def project_context(self,sid,term,sup):
        # Student parent lock serializes creation of projects for that student.
        if not fetch_one(f'SELECT STUDENT_ID FROM {t("STUDENT")} WHERE STUDENT_ID=? FOR UPDATE',(sid,)):return None
        student=fetch_one(f'''SELECT s.STUDENT_ID FROM {t('STUDENT')} s JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID WHERE s.STUDENT_ID=? AND s.STUDENT_STATUS='ACTIVE' AND u.ACCOUNT_STATUS='ACTIVE' AND u.ROLE='STUDENT' ''',(sid,))
        instructor=fetch_one(f'''SELECT i.INSTRUCTOR_ID FROM {t('INSTRUCTOR')} i JOIN {t('LMS_USER')} u ON u.USER_ID=i.USER_ID WHERE i.INSTRUCTOR_ID=? AND u.ACCOUNT_STATUS='ACTIVE' AND u.ROLE='INSTRUCTOR' ''',(sup,))
        dates=fetch_one(f'''SELECT TO_CHAR(SEMESTER_START_DATE,'YYYY-MM-DD') AS START_DATE,TO_CHAR(SEMESTER_END_DATE,'YYYY-MM-DD') AS END_DATE FROM {t('SEMESTER')} WHERE SEMESTER_ID=? AND TRUNC(SEMESTER_END_DATE)>=TRUNC(SYSDATE)''',(term,))
        return (date_value(dates['start_date']),date_value(dates['end_date'])) if student and instructor and dates else None
    def project(self,sid,term,lock=False):
        return fetch_one(f'SELECT STUDENT_ID,SEMESTER_ID,SUPERVISOR_ID,PROJECT_KIND,TITLE,STATUS,REVISION FROM {t("EDU45_PROJECT")} WHERE STUDENT_ID=? AND SEMESTER_ID=?'+(' FOR UPDATE' if lock else ''),(sid,term))
    def milestones(self,sid,term):
        return fetch_all(f'''SELECT MILESTONE_NO,TITLE,TO_CHAR(DUE_DATE,'YYYY-MM-DD') AS DUE_DATE,STATUS,FEEDBACK FROM {t('EDU45_MILESTONE')} WHERE STUDENT_ID=? AND SEMESTER_ID=? ORDER BY MILESTONE_NO''',(sid,term))
    def insert_project(self,sid,term,sup,kind,title,ms):
        one(f'INSERT INTO {t("EDU45_PROJECT")} (STUDENT_ID,SEMESTER_ID,SUPERVISOR_ID,PROJECT_KIND,TITLE) VALUES (?,?,?,?,?)',(sid,term,sup,kind,title))
        for i,(name,due) in enumerate(ms,1):one(f'INSERT INTO {t("EDU45_MILESTONE")} (STUDENT_ID,SEMESTER_ID,MILESTONE_NO,TITLE,DUE_DATE) VALUES (?,?,?,?,?)',(sid,term,i,name,due))
    def review(self,sid,term,num,status,feedback,expected):
        one(f'UPDATE {t("EDU45_MILESTONE")} SET STATUS=?,FEEDBACK=? WHERE STUDENT_ID=? AND SEMESTER_ID=? AND MILESTONE_NO=?',(status,feedback,sid,term,num))
        one(f'UPDATE {t("EDU45_PROJECT")} SET REVISION=REVISION+1 WHERE STUDENT_ID=? AND SEMESTER_ID=? AND REVISION=?',(sid,term,expected))
    def close(self,sid,term,expected):
        one(f"UPDATE {t('EDU45_PROJECT')} SET STATUS='COMPLETED',REVISION=REVISION+1 WHERE STUDENT_ID=? AND SEMESTER_ID=? AND REVISION=?",(sid,term,expected))
    def active_supervisor(self,sup):
        return fetch_one(f"""SELECT i.INSTRUCTOR_ID FROM {t('INSTRUCTOR')} i JOIN {t('LMS_USER')} u ON u.USER_ID=i.USER_ID
          WHERE i.INSTRUCTOR_ID=? AND u.ACCOUNT_STATUS='ACTIVE' AND u.ROLE='INSTRUCTOR' FOR UPDATE OF u.ACCOUNT_STATUS""",(sup,)) is not None
    def reassign(self,sid,term,sup,expected):
        one(f"UPDATE {t('EDU45_PROJECT')} SET SUPERVISOR_ID=?,REVISION=REVISION+1 WHERE STUDENT_ID=? AND SEMESTER_ID=? AND REVISION=? AND STATUS='ACTIVE'",(sup,sid,term,expected))
    def projects(self,user,term):
        if not getattr(user,'is_authenticated',False):raise BusinessRuleError('Authentication required.')
        args=[];where='1=1'
        if term is not None:where+=' AND p.SEMESTER_ID=?';args.append(term)
        if user.role=='STUDENT':where+=' AND p.STUDENT_ID=?';args.append(ident(user.student_id))
        elif user.role=='INSTRUCTOR':where+=' AND p.SUPERVISOR_ID=?';args.append(ident(user.instructor_id))
        elif user.role!='ADMIN':raise BusinessRuleError('Invalid role.')
        rows=fetch_all(f'''SELECT p.STUDENT_ID,p.SEMESTER_ID,p.SUPERVISOR_ID,p.TITLE,p.PROJECT_KIND,p.STATUS,p.REVISION,
          NVL(m.TOTAL_COUNT,0) AS TOTAL_COUNT,NVL(m.ACCEPTED_COUNT,0) AS ACCEPTED_COUNT,
          NVL(m.PENDING_COUNT,0) AS PENDING_COUNT,NVL(m.REVISION_COUNT,0) AS REVISION_COUNT,
          NVL(m.OVERDUE_COUNT,0) AS OVERDUE_COUNT,TO_CHAR(m.NEXT_DUE,'YYYY-MM-DD') AS NEXT_DUE
          FROM {t('EDU45_PROJECT')} p LEFT JOIN (
            SELECT STUDENT_ID,SEMESTER_ID,COUNT(*) AS TOTAL_COUNT,
              SUM(CASE WHEN STATUS='ACCEPTED' THEN 1 ELSE 0 END) AS ACCEPTED_COUNT,
              SUM(CASE WHEN STATUS='PENDING' THEN 1 ELSE 0 END) AS PENDING_COUNT,
              SUM(CASE WHEN STATUS='REVISION_REQUIRED' THEN 1 ELSE 0 END) AS REVISION_COUNT,
              SUM(CASE WHEN STATUS<>'ACCEPTED' AND DUE_DATE<TRUNC(SYSDATE) THEN 1 ELSE 0 END) AS OVERDUE_COUNT,
              MIN(CASE WHEN STATUS<>'ACCEPTED' THEN DUE_DATE END) AS NEXT_DUE
            FROM {t('EDU45_MILESTONE')} GROUP BY STUDENT_ID,SEMESTER_ID
          ) m ON m.STUDENT_ID=p.STUDENT_ID AND m.SEMESTER_ID=p.SEMESTER_ID
          WHERE {where} ORDER BY p.SEMESTER_ID,p.STUDENT_ID FETCH FIRST 501 ROWS ONLY''',tuple(args))
        if len(rows)>500:raise BusinessRuleError('Project inventory too large.')
        return rows

# Read-only on Migration 26 or later. Findings count records, not personal identities.
def integrity_counts(term):
    if not fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?',(term,)):raise BusinessRuleError('Semester not found.')
    checks={
      'cross_offering_marks':f'''SELECT COUNT(*) AS N FROM {t('STUDENT_MARK')} m JOIN {t('ENROLLMENT')} e ON e.ENROLLMENT_ID=m.ENROLLMENT_ID JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=m.COMPONENT_ID JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE o.SEMESTER_ID=? AND gs.OFFERING_ID<>e.OFFERING_ID''',
      'out_of_range_marks':f'''SELECT COUNT(*) AS N FROM {t('STUDENT_MARK')} m JOIN {t('ENROLLMENT')} e ON e.ENROLLMENT_ID=m.ENROLLMENT_ID JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=m.COMPONENT_ID WHERE o.SEMESTER_ID=? AND (m.MARKS_OBTAINED<0 OR m.MARKS_OBTAINED>ac.MAX_MARKS)''',
      'over_capacity_offerings':f'''SELECT COUNT(*) AS N FROM {t('COURSE_OFFERING')} o WHERE o.SEMESTER_ID=? AND o.CAPACITY<(SELECT COUNT(*) FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=o.OFFERING_ID AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED'))''',
      'duplicate_active_course_groups':f'''SELECT COUNT(*) AS N FROM (SELECT e.STUDENT_ID,o.COURSE_ID FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID WHERE o.SEMESTER_ID=? AND e.ENROLLMENT_STATUS='ENROLLED' GROUP BY e.STUDENT_ID,o.COURSE_ID HAVING COUNT(*)>1)''',
      'legacy_waitlisted_with_marks':f'''SELECT COUNT(*) AS N FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID WHERE o.SEMESTER_ID=? AND e.ENROLLMENT_STATUS='WAITLISTED' AND EXISTS (SELECT 1 FROM {t('STUDENT_MARK')} m WHERE m.ENROLLMENT_ID=e.ENROLLMENT_ID)''',
    }
    return {k:int(fetch_one(sql,(term,))['n']) for k,sql in checks.items()}
