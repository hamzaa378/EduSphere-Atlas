from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all
from database.schema import object_name as t
from .repository import create_offering,get_active_instructors_by_ids
from core.exceptions import BusinessRuleError

class OracleRollover:
    transaction=staticmethod(oracle_transaction)
    def snapshot(self,source,target,*,lock):
        if lock:
            for sid in sorted((source,target)):
                fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=? FOR UPDATE',(sid,))
        terms=fetch_all(f'''SELECT SEMESTER_ID,TO_CHAR(SEMESTER_START_DATE,'YYYY-MM-DD') AS START_DATE,
            TO_CHAR(SEMESTER_END_DATE,'YYYY-MM-DD') AS END_DATE,TO_CHAR(SYSDATE,'YYYY-MM-DD') AS TODAY
            FROM {t('SEMESTER')} WHERE SEMESTER_ID IN (?,?) ORDER BY SEMESTER_ID''',(source,target))
        for term in terms:term['semester_id']=int(term['semester_id'])
        rows=fetch_all(f'''SELECT OFFERING_ID,COURSE_ID,SEMESTER_ID,SECTION_CODE,SLOT_DAY,START_TIME,END_TIME,CAPACITY,OFFERING_STATUS
            FROM {t('COURSE_OFFERING')} WHERE SEMESTER_ID IN (?,?) ORDER BY OFFERING_ID FETCH FIRST 1501 ROWS ONLY''',(source,target))
        if len(rows)>1500:raise BusinessRuleError('Rollover inventory too large.')
        byid={int(r['offering_id']):r for r in rows}
        for r in rows:r['instructor_ids']=[]
        assignments=fetch_all(f'''SELECT oi.OFFERING_ID,oi.INSTRUCTOR_ID FROM {t('OFFERING_INSTRUCTOR')} oi
            JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=oi.OFFERING_ID WHERE co.SEMESTER_ID IN (?,?)
            ORDER BY oi.OFFERING_ID,oi.INSTRUCTOR_ID FETCH FIRST 10001 ROWS ONLY''',(source,target))
        if len(assignments)>10000:raise BusinessRuleError('Instructor inventory too large.')
        for r in assignments:byid[int(r['offering_id'])]['instructor_ids'].append(int(r['instructor_id']))
        ids=sorted({int(r['instructor_id']) for r in assignments})
        active=[]
        for i in range(0,len(ids),500):active.extend(int(r['instructor_id']) for r in get_active_instructors_by_ids(ids[i:i+500]))
        return terms,rows,active
    def create(self,actor,row):
        result=create_offering(actor,row,row['instructor_ids'])
        return {'source_offering_id':row['source_offering_id'],'offering_id':int(result['offering_id'])}
