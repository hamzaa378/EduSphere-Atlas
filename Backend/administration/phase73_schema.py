from .phase48_inventory import expected_tables
from .phase67_schema import NEW as P31
from .phase69_schema import NEW as P32,assess as prior_assess,visible_schema as prior_visible
NEW={'EDU73_GRADE_LOCK','EDU73_PUBLICATION','EDU73_COHORT','EDU73_CERTIFICATE','EDU73_OFFICIAL_TEAM','EDU73_GROUP_CONSENT'}
BASE=expected_tables(30)|P31|P32
PROJECTIONS={'EDU73_GRADE_LOCK':('SEMESTER_ID','REVISION','LOCK_STATE','ACTOR_ID','REASON','CHANGED_AT'),'EDU73_PUBLICATION':('ENROLLMENT_ID','ACTOR_ID','APPROVED_PERCENT','APPROVED_GRADE','REASON','APPROVED_AT')}
PROJECTIONS.update(EDU73_COHORT=('PROGRAM_ID','BATCH','REVISION','POLICY_REVISION','ACTOR_ID','REASON','CHANGED_AT'),EDU73_CERTIFICATE=('STUDENT_ID','REVISION','CERT_STATE','SNAPSHOT_JSON','SNAPSHOT_SHA256','ACTOR_ID','REASON','ISSUED_AT'))
PROJECTIONS.update(EDU73_OFFICIAL_TEAM=('TEAM_ID','CREATED_BY','CREATED_AT'),EDU73_GROUP_CONSENT=('TEAM_ID','STUDENT_ID','ACTOR_ID','REVISION_ID','SUBMISSION_ID','CONSENTED_AT'))
def visible_schema(names,flags):
    names=set(names);installed=names==BASE|NEW;active=bool(flags.get('grade_governance'))
    base=prior_visible(names-NEW if installed else names,flags)
    if installed:base.update(visible_stage='33',visible_table_count=len(names))
    if active or installed:base['features'].append({'name':'grade_governance','configured':active,'tables_visible':installed,'status':'CONFIGURED' if installed and active else 'REVIEW'})
    if active!=installed:base['status']='REVIEW'
    return base

def assess(stage,names,invalid,flags,probe):
    if stage!=33:
        result=prior_assess(stage,names,invalid,flags,probe)
        if flags.get('grade_governance'):result['failures'].append('Grade governance requires stage33.');result['status']='REVIEW'
        return result
    names=set(names);result=prior_assess(32,names-NEW,invalid,flags,probe)
    result['expected_stage']=33;result['visibility']=visible_schema(names,flags)
    if names!=BASE|NEW or result['visibility']['status']!='PASS':result['failures'].append('Exact stage33 inventory or mandatory feature activation mismatch.')
    for table,cols in PROJECTIONS.items():
        try:probe(table,cols);result['projections'].append({'table':table,'status':'PASS'})
        except Exception:result['projections'].append({'table':table,'status':'REVIEW'});result['failures'].append('SELECT projection unavailable: '+table)
    result['status']='REVIEW' if result['failures'] else 'PASS'
    return result
