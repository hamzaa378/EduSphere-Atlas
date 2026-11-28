"""Read-only aggregate demand and waitlist inventory. No enrollment transitions."""
from academics.registration_eligibility import require_role, ident
from core.exceptions import BusinessRuleError
MAX_OFFERINGS=500


def project(rows):
    if len(rows)>MAX_OFFERINGS:raise BusinessRuleError('Registration report exceeds safe limit.')
    seen=set();out=[]
    for row in rows:
        oid=int(row['offering_id']);cap=int(row['capacity']);occupied=int(row['occupied']);waiting=int(row['waitlisted'])
        if oid in seen or cap<=0 or min(occupied,waiting)<0:raise BusinessRuleError('Invalid registration inventory.')
        seen.add(oid); available=max(0,cap-occupied)
        out.append({'offering_id':oid,'course_code':row['course_code'],'section_code':row['section_code'],
                    'offering_status':row['offering_status'],'capacity':cap,'occupied':occupied,'available':available,'waitlisted':waiting,
                    'unallocated_demand':max(0,waiting-available),'over_capacity':occupied>cap,
                    'legacy_waitlisted':int(row.get('legacy_waitlisted',waiting)),
                    'isolated_waitlisted':int(row.get('isolated_waitlisted',0))})
    return sorted(out,key=lambda r:(-r['unallocated_demand'],-r['waitlisted'],r['offering_id']))


def report(user,term,repo):
    require_role(user,'ADMIN');term=ident(term); rows=project(repo(term))
    return {'semester_id':term,'read_only':True,'offering_count':len(rows),'offerings':rows,
            'total_waitlisted':sum(r['waitlisted'] for r in rows),'total_unallocated_demand':sum(r['unallocated_demand'] for r in rows)}
