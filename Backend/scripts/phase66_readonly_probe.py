"""Execute new SELECTs against the configured application account; no HTTP or DML."""
import os,sys,json,re,traceback
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

ATTENDANCE_FIELDS=('enrollment_id','offering_id','student_id','semester_id','expected','recorded','present','absent','late','excused')

def attendance_numeric_types(data):
    # Report only Python types for fixed aggregate columns, never row values.
    return {k:sorted({type(row.get(k)).__name__ for row in data}) for k in ATTENDANCE_FIELDS}

def safe_failure(exc,stage,statuses):
    chain=[];seen=set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        chain.append({'exception_type':type(exc).__name__,
                      'oracle_codes':sorted(set(re.findall(r'ORA-\d{5}',str(exc)))),
                      'frames':[{'file':Path(f.filename).name,'line':f.lineno,'function':f.name}
                                for f in traceback.extract_tb(exc.__traceback__)]})
        exc=exc.__cause__ or exc.__context__
    return {'status':'FAIL','stage':stage,'completed_probes':dict(statuses),'errors':chain}

def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django
    django.setup()
    from database.connection import close_thread_connection
    from database.query import fetch_one
    from database.schema import object_name as t
    from administration.phase65_transfer_repository import OracleSectionTransfer
    from administration.phase65_transfer import transfer
    from academics.registration_repository import configured_policy
    from attendance.phase65_triage import triage
    from attendance.phase65_triage_repository import rows
    from django.conf import settings
    statuses={}
    stage='account_and_term'
    try:
        who=fetch_one("SELECT SYS_CONTEXT('USERENV','SESSION_USER') AS WHO FROM DUAL")
        if not who or who['who'].upper()!='EDUSPHERE_APP':raise RuntimeError('App account required')
        admin=fetch_one(f"SELECT USER_ID FROM {t('LMS_USER')} WHERE ROLE='ADMIN' AND ACCOUNT_STATUS='ACTIVE' ORDER BY USER_ID FETCH FIRST 1 ROW ONLY")
        term=fetch_one(f"SELECT SEMESTER_ID FROM {t('SEMESTER')} ORDER BY SEMESTER_ID DESC FETCH FIRST 1 ROW ONLY")
        if not admin or not term:raise RuntimeError('Active admin and term required')
        user=SimpleNamespace(role='ADMIN',is_authenticated=True,user_id=int(admin['user_id']))
        stage='attendance_triage'
        def observed_rows(term_id):
            data=rows(term_id)
            print('ATTENDANCE_NUMERIC_TYPES: '+json.dumps(attendance_numeric_types(data),sort_keys=True))
            print('ATTENDANCE_ROSTER_ROWS: '+str(len(data)))
            return data
        report=triage(user,int(term['semester_id']),75,observed_rows)
        statuses['attendance_triage']='PASS' if report['enrollment_count'] else 'NOT_EXERCISED_EMPTY_ROSTER'
        stage='early_unused_sql' 
        repo=OracleSectionTransfer()
        # Execute the early-unused query even when no matching transfer pair exists.
        offering=fetch_one(f"SELECT OFFERING_ID,SEMESTER_ID FROM {t('COURSE_OFFERING')} ORDER BY OFFERING_ID FETCH FIRST 1 ROW ONLY")
        if offering:
            repo.early_unused(0,int(offering['offering_id']),int(offering['semester_id']));statuses['early_unused_sql']='PASS'
        else:statuses['early_unused_sql']='NOT_EXERCISED'
        stage='transfer_preview'
        pair=fetch_one(f'''SELECT e.STUDENT_ID,e.OFFERING_ID AS SOURCE_ID,b.OFFERING_ID AS DESTINATION_ID
           FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} a ON a.OFFERING_ID=e.OFFERING_ID
           JOIN {t('COURSE_OFFERING')} b ON b.COURSE_ID=a.COURSE_ID AND b.SEMESTER_ID=a.SEMESTER_ID AND b.OFFERING_ID<>a.OFFERING_ID
           WHERE e.ENROLLMENT_STATUS='ENROLLED' ORDER BY e.ENROLLMENT_ID,b.OFFERING_ID FETCH FIRST 1 ROW ONLY''')
        if pair:
            transfer(user,dict(student_id=int(pair['student_id']),source_offering_id=int(pair['source_id']),destination_offering_id=int(pair['destination_id']),reason='Read-only SQL verification'),repo,configured_policy,settings.SECRET_KEY)
            statuses['transfer_preview']='PASS'
        else:statuses['transfer_preview']='NOT_EXERCISED_NO_MATCHING_PAIR'
        print(json.dumps(statuses,indent=2))
        print('PASS: Phase66 read-only SQL probe. Missing fixture branches remain NOT_EXERCISED. No transfer write or HTTP acceptance.')
        return 0
    except Exception as exc:
        print(json.dumps(safe_failure(exc,stage,statuses),indent=2))
        print('REVIEW: Phase66 read-only SQL probe failed. No DML attempted.')
        return 1
    finally:close_thread_connection()
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(json.dumps(safe_failure(exc,'startup_or_cleanup',{}),indent=2));sys.exit(1)
