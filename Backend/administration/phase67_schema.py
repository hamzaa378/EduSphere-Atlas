from .phase48_inventory import expected_tables,visible_schema as legacy
from .phase50_preflight import assess as legacy_assess
NEW={'EDU67_EVIDENCE','EDU67_BOOKMARK'}
PROJECTIONS={'EDU67_EVIDENCE':('STUDENT_ID','SEMESTER_ID','MILESTONE_NO','VERSION_NO','BODY','STATUS','FEEDBACK','SUBMITTED_BY','SUBMITTED_AT','REVIEWED_BY','REVIEWED_AT'), 'EDU67_BOOKMARK':('USER_ID','MATERIAL_ID','SAVED_AT')}

def visible_schema(names,flags):
    names=set(names);enabled=bool(flags.get('persistence'))
    installed=names==expected_tables(30)|NEW
    base=legacy(names-NEW if installed else names,flags)
    if installed:
        base.update(visible_stage='31',visible_table_count=len(names))
    # Keep legacy response shape on stage30 when disabled; no claim from flag alone.
    if installed or enabled:
        base['features'].append({'name':'persistence','configured':enabled,'tables_visible':installed,'status':'CONFIGURED' if installed and enabled else 'DISABLED' if installed else 'REVIEW'})
    if enabled and not installed:base['status']='REVIEW'
    return base

def assess(stage,names,invalid,flags,probe):
    if stage!=31:
        result=legacy_assess(stage,names,invalid,flags,probe)
        if flags.get('persistence'):
            result['status']='REVIEW';result['failures'].append('Persistence requires stage31.')
        return result
    names=set(names)
    result=legacy_assess(30,names-NEW,invalid,flags,probe)
    result['expected_stage']=31;result['visibility']=visible_schema(names,flags)
    if names!=expected_tables(30)|NEW or result['visibility']['status']!='PASS':result['failures'].append('Exact stage31 inventory or configuration mismatch.')
    for table,cols in PROJECTIONS.items():
        try:probe(table,cols);result['projections'].append({'table':table,'status':'PASS'})
        except Exception:result['projections'].append({'table':table,'status':'REVIEW'});result['failures'].append('SELECT projection unavailable: '+table)
    result['status']='REVIEW' if result['failures'] else 'PASS'
    return result
