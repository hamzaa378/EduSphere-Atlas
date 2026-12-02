"""Opt-in bounded app-account SELECT benchmark; no DML, DDL, locks or plans.
Uses only a selected offering, reports counts/timing and connection counters.
Run on a staging database with representative data, not at peak load.
"""
import argparse,json,os,sys,time,statistics,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--offering-id',type=int,required=True);p.add_argument('--sessions',type=int,choices=(1,2,3,4),default=2)
    p.add_argument('--repeats',type=int,choices=range(1,6),default=3);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-staging-read',action='store_true');a=p.parse_args()
    if not a.confirm_staging_read or not 1<=a.offering_id<=2147483647:p.error('Explicit staging confirmation and positive offering ID required.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
    import django;django.setup()
    from database.connection import oracle_connection,close_thread_connection,connection_statistics
    from database.schema import object_name as t
    queries={'enrollments':f'SELECT COUNT(*) FROM {t("ENROLLMENT")} WHERE OFFERING_ID=?',
        'quiz_attempts':f'SELECT COUNT(*) FROM {t("QUIZ_ATTEMPT")} qa JOIN {t("QUIZ")} q ON q.QUIZ_ID=qa.QUIZ_ID WHERE q.OFFERING_ID=?',
        'assignment_versions':f'SELECT COUNT(*) FROM {t("ASSIGNMENT_SUBMISSION")} s JOIN {t("ASSIGNMENT")} a ON a.ASSIGNMENT_ID=s.ASSIGNMENT_ID LEFT JOIN {t("ASSESSMENT_COMPONENT")} ac ON ac.COMPONENT_ID=a.COMPONENT_ID LEFT JOIN {t("GRADING_SCHEME")} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?'}
    barrier=threading.Barrier(a.sessions,timeout=30)
    def worker(_):
        rows=[]
        try:
            with oracle_connection() as conn:
                conn.timeout=15
                cursor=conn.cursor()
                try:
                    cursor.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER') FROM DUAL")
                    if cursor.fetchone()[0].upper()!='EDUSPHERE_APP':raise RuntimeError('Expected application account.')
                    cursor.execute(f'SELECT COUNT(*) FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=?',(a.offering_id,))
                    if int(cursor.fetchone()[0])!=1:raise RuntimeError('Offering does not exist.')
                    barrier.wait()
                    for _ in range(a.repeats):
                        for name,sql in queries.items():
                            start=time.perf_counter();cursor.execute(sql,(a.offering_id,));count=int(cursor.fetchone()[0]);elapsed=(time.perf_counter()-start)*1000
                            rows.append({'query':name,'ms':round(elapsed,3),'count':count})
                finally:cursor.close()
            return rows
        finally:close_thread_connection()
    try:
        with ThreadPoolExecutor(max_workers=a.sessions) as pool:rows=[r for batch in pool.map(worker,range(a.sessions)) for r in batch]
        summary={name:{'samples':len([r for r in rows if r['query']==name]),'median_ms':round(statistics.median(r['ms'] for r in rows if r['query']==name),3),'max_ms':max(r['ms'] for r in rows if r['query']==name),'observed_counts':sorted({r['count'] for r in rows if r['query']==name})} for name in queries}
        report={'status':'PASS_READ_BENCHMARK','sessions':a.sessions,'repeats':a.repeats,'query_summary':summary,'connections':connection_statistics(),'note':'Read-only timing, not execution plans or transaction/concurrency certification. Counts may change on a concurrently modified database.'}
    except Exception:
        report={'status':'REVIEW','note':'Oracle benchmark did not complete. Inspect private local configuration; no raw driver errors included.'}
    a.report.write_text(json.dumps(report,indent=2),encoding='utf-8');print(report['status']);return int(report['status']!='PASS_READ_BENCHMARK')

if __name__=='__main__':sys.exit(main())
