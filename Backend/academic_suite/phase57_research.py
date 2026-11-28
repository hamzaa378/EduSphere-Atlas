"""Read-only research inventory projection. No additional schema or writes."""
from datetime import date
from core.exceptions import BusinessRuleError

COUNTS=('total_count','accepted_count','pending_count','revision_count','overdue_count')

def integer(v,lo=0,hi=2147483647):
    # Oracle NUMBER may arrive as Decimal; reject fractional, null and boolean.
    try:
        if isinstance(v,(bool,str)) or not lo<=int(v)<=hi or v!=int(v):raise ValueError()
        return int(v)
    except (TypeError,ValueError,OverflowError,ArithmeticError):
        raise BusinessRuleError('Invalid research inventory aggregate.') from None

def research_inventory(rows,term):
    if not isinstance(rows,list) or len(rows)>500:raise BusinessRuleError('Research inventory exceeds supported scope.')
    out=[];seen=set();totals={k:0 for k in COUNTS};supervisors={}
    for row in rows:
        if not isinstance(row,dict):raise BusinessRuleError('Invalid research inventory.')
        r={k:integer(row.get(k),1) for k in ('student_id','semester_id','supervisor_id','revision')}
        key=(r['student_id'],r['semester_id'])
        if key in seen or (term is not None and r['semester_id']!=term):raise BusinessRuleError('Research inventory scope mismatch.')
        seen.add(key)
        r.update({k:integer(row.get(k),0,20) for k in COUNTS})
        if not 1<=r['total_count']<=20 or r['total_count']!=r['accepted_count']+r['pending_count']+r['revision_count'] or r['overdue_count']>r['pending_count']+r['revision_count']:
            raise BusinessRuleError('Inconsistent research milestone counts.')
        status=row.get('status');kind=row.get('project_kind');title=row.get('title');due=row.get('next_due')
        if status not in ('ACTIVE','COMPLETED') or kind not in ('THESIS','CAPSTONE') or not isinstance(title,str) or not title.strip() or len(title)>200:
            raise BusinessRuleError('Invalid research project metadata.')
        if status=='COMPLETED' and r['accepted_count']!=r['total_count']:raise BusinessRuleError('Completed project has open milestones.')
        if r['accepted_count']==r['total_count']:
            if due is not None:raise BusinessRuleError('Unexpected open milestone date.')
        else:
            try:
                if not isinstance(due,str) or date.fromisoformat(due).isoformat()!=due:raise ValueError()
            except (TypeError,ValueError):raise BusinessRuleError('Invalid open milestone date.') from None
        r.update(status=status,project_kind=kind,title=title,next_due=due,ready_to_complete=status=='ACTIVE' and r['accepted_count']==r['total_count'])
        out.append(r)
        sup=supervisors.setdefault(r['supervisor_id'],{'supervisor_id':r['supervisor_id'],'projects':0,'active':0,'completed':0,'overdue_count':0,'revision_count':0,'ready_to_complete':0})
        sup['projects']+=1;sup['active']+=status=='ACTIVE';sup['completed']+=status=='COMPLETED';sup['overdue_count']+=r['overdue_count'];sup['revision_count']+=r['revision_count'];sup['ready_to_complete']+=r['ready_to_complete']
        for k in COUNTS:totals[k]+=r[k]
    totals.update(projects=len(out),active=sum(r['status']=='ACTIVE' for r in out),completed=sum(r['status']=='COMPLETED' for r in out),ready_to_complete=sum(r['ready_to_complete'] for r in out))
    return {'projects':out,'totals':totals,'supervisors':sorted(supervisors.values(),key=lambda s:s['supervisor_id']),'semester_id':term,'read_only':True}
