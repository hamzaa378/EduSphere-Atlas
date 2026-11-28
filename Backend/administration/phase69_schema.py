from .phase48_inventory import expected_tables
from .phase67_schema import NEW as PRIOR,assess as prior_assess,visible_schema as prior_visible
NEW={'EDU68_EXTENSION','EDU69_POLICY','EDU69_REQUIRED'}
PROJECTIONS={'EDU68_EXTENSION':('ASSIGNMENT_ID','STUDENT_ID','REVISION','DUE_DATE','REASON','APPROVED_BY','APPROVED_AT'),'EDU69_POLICY':('PROGRAM_ID','REVISION','REPEAT_POLICY','PASS_POINT','TARGET_CREDITS','REQUIRED_COUNT','REASON','APPROVED_BY','APPROVED_AT'),'EDU69_REQUIRED':('PROGRAM_ID','REVISION','COURSE_ID')}

def visible_schema(names,flags):
    names=set(names);installed=names==expected_tables(30)|PRIOR|NEW;active=bool(flags.get('institutional'))
    base=prior_visible(names-NEW if installed else names,flags)
    if installed:base.update(visible_stage='32',visible_table_count=len(names))
    if active or installed:base['features'].append({'name':'institutional','configured':active,'tables_visible':installed,'status':'CONFIGURED' if installed and active else 'DISABLED' if installed else 'REVIEW'})
    if active and not installed:base['status']='REVIEW'
    return base

def assess(stage,names,invalid,flags,probe):
    if stage!=32:
        result=prior_assess(stage,names,invalid,flags,probe)
        if flags.get('institutional'):result['failures'].append('Institutional extensions require stage32.');result['status']='REVIEW'
        return result
    names=set(names);result=prior_assess(31,names-NEW,invalid,flags,probe)
    result['expected_stage']=32;result['visibility']=visible_schema(names,flags)
    if names!=expected_tables(30)|PRIOR|NEW or result['visibility']['status']!='PASS':result['failures'].append('Exact stage32 inventory mismatch.')
    for table,cols in PROJECTIONS.items():
        try:probe(table,cols);result['projections'].append({'table':table,'status':'PASS'})
        except Exception:result['projections'].append({'table':table,'status':'REVIEW'});result['failures'].append('SELECT projection unavailable: '+table)
    result['status']='REVIEW' if result['failures'] else 'PASS'
    return result
