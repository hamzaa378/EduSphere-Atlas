// Project recorded gradebook cells without recalculating or imputing grades.
export function matrixCell(row,id){
 const cells=Array.isArray(row?.components)?row.components.filter(c=>String(c.component_id)===String(id)):[]
 return cellFromMatches(cells)
}
function cellFromMatches(cells){
 if(cells.length!==1)return {label:'Unavailable',state:'unknown'}
 const c=cells[0]
 if(c.has_mark===false)return {label:'Missing',state:'missing'}
 const valid=v=>(typeof v==='number'||(typeof v==='string'&&/^\d+(?:\.\d+)?$/.test(v.trim())))&&Number.isFinite(Number(v))
 if(c.has_mark!==true||!valid(c.marks_obtained)||!valid(c.max_marks)||Number(c.max_marks)<=0||Number(c.marks_obtained)<0||Number(c.marks_obtained)>Number(c.max_marks))return {label:'Unavailable',state:'unknown'}
 return {label:`${c.marks_obtained} / ${c.max_marks}`,state:'recorded'}
}
export function matrixPage(rows,page,size=25){
 const count=Array.isArray(rows)?rows.length:0
 const pages=Math.max(1,Math.ceil(count/size)),current=Math.min(pages,Math.max(1,Number.isInteger(page)?page:1))
 return {page:current,pages,rows:(rows||[]).slice((current-1)*size,current*size)}
}

// Coverage counts are descriptive of the loaded, filtered enrollment projection only.
// Never infer a missing score from a missing/ambiguous cell or modify a recorded mark.
export function matrixCoverage(rows,components){
 const unique=new Map()
 for(const c of components||[]){
  const id=String(c?.component_id??'')
  if(!/^[1-9]\d*$/.test(id))continue
  if(unique.has(id)){unique.get(id).ambiguous=true;continue}
  unique.set(id,{id,name:c.component_name||`Assessment ${id}`,ambiguous:false,recorded:0,missing:0,unknown:0})
 }
 for(const row of rows||[]){
  const index=new Map()
  for(const cell of Array.isArray(row?.components)?row.components:[]){
   const id=String(cell.component_id)
   if(!unique.has(id))continue
   if(!index.has(id))index.set(id,[])
   index.get(id).push(cell)
  }
  for(const c of unique.values())c[c.ambiguous?'unknown':cellFromMatches(index.get(c.id)||[]).state]++
 }
 const byComponent=[...unique.values()]
 return {byComponent,totals:byComponent.reduce((a,c)=>({recorded:a.recorded+c.recorded,missing:a.missing+c.missing,unknown:a.unknown+c.unknown}),{recorded:0,missing:0,unknown:0})}
}

// Exception triage uses the current authorized projection. Does not infer marks.
export function enrollmentExceptions(rows,components){
 const ids=new Map()
 for(const c of components||[]){const id=String(c?.component_id??'');if(/^[1-9]\d*$/.test(id))ids.set(id,(ids.get(id)||0)+1)}
 const output=[]
 for(const row of rows||[]){
  const index=new Map()
  for(const cell of Array.isArray(row?.components)?row.components:[]){const id=String(cell.component_id);if(ids.has(id)){if(!index.has(id))index.set(id,[]);index.get(id).push(cell)}}
  let missing=0,unknown=0
  for(const [id,count] of ids){const state=count===1?cellFromMatches(index.get(id)||[]).state:'unknown';if(state==='missing')missing++;else if(state==='unknown')unknown++}
  if(missing||unknown)output.push({enrollment_id:row.enrollment_id,student_id:row.student_id,missing,unknown})
 }
 return output
}
