"""Exact Stage34 visibility and projection gate; previous stages are unchanged."""
from .phase73_schema import BASE as B32,NEW as P33,assess as prior_assess,visible_schema as prior_visible
BASE=B32|P33
PROJECTIONS={'EDU75_OUTCOME_SNAPSHOT':('PROGRAM_ID','SEMESTER_ID','REVISION','PROGRAM_REVISION','LOCK_REVISION','SNAPSHOT_JSON','SNAPSHOT_SHA256','ACTOR_ID','REASON','CREATED_AT'),'EDU75_ATTENDANCE_CASE':('ENROLLMENT_ID','REVISION','CASE_STATE','NOTE','ACTOR_ID','CREATED_AT'),'EDU75_RESEARCH_FILE':('STUDENT_ID','SEMESTER_ID','MILESTONE_NO','VERSION_NO','FILE_DATA','SIZE_BYTES','FILE_SHA256','ACTOR_ID','CREATED_AT')}
NEW=set(PROJECTIONS)
COLUMNS={'EDU68_EXTENSION':('GRANT_STATE',),'ASSIGNMENT_SUBMISSION':('EFFECTIVE_DUE_AT_SUBMISSION',)}
def visible_schema(names,flags):
    names=set(names);installed=names==BASE|NEW;active=bool(flags.get('final_workflows'))
    result=prior_visible(names-NEW if installed else names,flags)
    if installed:result.update(visible_stage='34',visible_table_count=len(names))
    if installed or active:result['features'].append({'name':'final_workflows','configured':active,'tables_visible':installed,'status':'CONFIGURED' if installed and active else 'REVIEW'})
    if active!=installed:result['status']='REVIEW'
    return result

def assess(stage,names,invalid,flags,probe):
    if stage!=34:
        r=prior_assess(stage,names,invalid,flags,probe)
        if flags.get('final_workflows'):r['failures'].append('Final workflows require Stage34.');r['status']='REVIEW'
        return r
    names=set(names);r=prior_assess(33,names-NEW,invalid,flags,probe);r['expected_stage']=34;r['visibility']=visible_schema(names,flags)
    if names!=BASE|NEW or r['visibility']['status']!='PASS':r['failures'].append('Exact Stage34 inventory or mandatory activation mismatch.')
    for table,cols in {**PROJECTIONS,**COLUMNS}.items():
        try:probe(table,cols);r['projections'].append({'table':table,'status':'PASS'})
        except Exception:r['projections'].append({'table':table,'status':'REVIEW'});r['failures'].append('Stage34 projection unavailable: '+table)
    r['status']='REVIEW' if r['failures'] else 'PASS';return r
