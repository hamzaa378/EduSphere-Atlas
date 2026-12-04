"""Opt-in bounded read benchmark on disposable synthetic Oracle staging; no row data exported."""
import argparse,json,os,sys,time,statistics
from pathlib import Path
QUERIES={
 'enrollment_lookup':'SELECT COUNT(*) FROM (SELECT ENROLLMENT_ID FROM EDUSPHERE_OWNER.ENROLLMENT WHERE OFFERING_ID=? AND ROWNUM<=1000)',
 'marks_lookup':'SELECT COUNT(*) FROM (SELECT MARK_ID FROM EDUSPHERE_OWNER.STUDENT_MARK WHERE ENROLLMENT_ID=? AND ROWNUM<=1000)',
 'submissions_lookup':'SELECT COUNT(*) FROM (SELECT SUBMISSION_ID FROM EDUSPHERE_OWNER.ASSIGNMENT_SUBMISSION WHERE ASSIGNMENT_ID=? AND ROWNUM<=1000)',
}

def measure(cur,ids,repeats,clock=time.perf_counter):
    if type(repeats) is not int or not 1<=repeats<=20 or set(ids)!=set(QUERIES) or any(type(v) is not int or not 1<=v<=2147483647 for v in ids.values()):raise ValueError('Invalid benchmark bounds')
    report={}
    for name,query in QUERIES.items():
        times=[];counts=[]
        for _ in range(repeats):
            start=clock();cur.execute(query,(ids[name],));row=cur.fetchone();times.append((clock()-start)*1000)
            if row is None or not 0<=int(row[0])<=1000:raise ValueError('Invalid benchmark response')
            counts.append(int(row[0]))
        report[name]={'samples':repeats,'median_ms':round(statistics.median(times),3),'max_ms':round(max(times),3),'nonempty_control':min(counts)>0,'stable_count':len(set(counts))==1}
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--offering-id',type=int,required=True);p.add_argument('--enrollment-id',type=int,required=True);p.add_argument('--assignment-id',type=int,required=True);p.add_argument('--repeats',type=int,default=5);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-synthetic-staging-read',action='store_true');a=p.parse_args()
    if a.report.exists() or not a.confirm_synthetic_staging_read:p.error('Fresh report and synthetic staging confirmation required')
    result={'status':'INCOMPLETE'};conn=None;cur=None
    try:
        import pyodbc
        conn=pyodbc.connect(os.environ['RC3G2_AUDIT_CONNECTION_STRING'],autocommit=False,timeout=5);conn.timeout=15;cur=conn.cursor();cur.execute('SET TRANSACTION READ ONLY')
        cur.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER'),SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL")
        if tuple(cur.fetchone())!=('EDUSPHERE_APP','XEPDB1'):raise ValueError('Wrong account')
        measurements=measure(cur,dict(enrollment_lookup=a.offering_id,marks_lookup=a.enrollment_id,submissions_lookup=a.assignment_id),a.repeats)
        result={'status':'MEASURED' if all(r['nonempty_control'] and r['stable_count'] for r in measurements.values()) else 'REVIEW_FIXTURE','queries':measurements,'note':'Bounded sequential read latency, not execution plans or throughput; no fixture IDs exported.'}
    except Exception:result={'status':'INCOMPLETE','note':'Read benchmark failed; inspect private configuration.'}
    finally:
        try:
            if cur is not None:cur.close()
            if conn is not None:conn.rollback()
        except Exception:result={'status':'INCOMPLETE','note':'Cleanup failed'}
        finally:
            if conn is not None:
                try:conn.close()
                except Exception:result={'status':'INCOMPLETE','note':'Close failed'}
    with a.report.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(result['status']);return int(result['status']!='MEASURED')
if __name__=='__main__':sys.exit(main())
