export function filterResearch(rows,query='',mode='ALL',supervisor=''){
  const q=String(query).trim().toLowerCase()
  return (rows??[]).filter(r=>(!supervisor||String(r.supervisor_id)===String(supervisor))&&`${r.title} ${r.project_kind} ${r.status} ${r.student_id} ${r.semester_id}`.toLowerCase().includes(q)&&(
    mode==='ALL'||mode==='ACTIVE'&&r.status==='ACTIVE'||mode==='COMPLETED'&&r.status==='COMPLETED'||mode==='OVERDUE'&&r.overdue_count>0||mode==='REVISION'&&r.revision_count>0||mode==='READY'&&r.ready_to_complete===true))
}
export function mappingCoverage(outcomes,componentIds,programOutcomes){
  const validIds=new Set(componentIds),validCodes=new Set(programOutcomes.map(p=>p.code)),usedIds=new Set(),usedCodes=new Set(),invalid=[]
  for(const [index,o] of outcomes.entries()){
    const staleIds=o.component_ids.filter(id=>!validIds.has(id)),staleCodes=o.plo_codes.filter(code=>!validCodes.has(code))
    o.component_ids.filter(id=>validIds.has(id)).forEach(id=>usedIds.add(id));o.plo_codes.filter(code=>validCodes.has(code)).forEach(code=>usedCodes.add(code))
    if(staleIds.length||staleCodes.length)invalid.push({index,staleIds,staleCodes})
  }
  return {invalid,unmappedComponents:componentIds.filter(id=>!usedIds.has(id)),unmappedProgramOutcomes:programOutcomes.filter(p=>!usedCodes.has(p.code)),incomplete:outcomes.filter(o=>!o.component_ids.some(id=>validIds.has(id))||!o.plo_codes.some(code=>validCodes.has(code))).length}
}
