// Project recorded gradebook cells without recalculating or imputing grades.
export function matrixCell(row,id){
 const cells=Array.isArray(row?.components)?row.components.filter(c=>String(c.component_id)===String(id)):[]
 if(cells.length!==1)return {label:'Unavailable',state:'unknown'}
 const c=cells[0]
 if(c.has_mark===false)return {label:'Missing',state:'missing'}
 const valid=v=>v!==null&&v!==undefined&&String(v).trim()!==''&&Number.isFinite(Number(v))
 if(c.has_mark!==true||!valid(c.marks_obtained)||!valid(c.max_marks)||Number(c.max_marks)<=0||Number(c.marks_obtained)<0||Number(c.marks_obtained)>Number(c.max_marks))return {label:'Unavailable',state:'unknown'}
 return {label:`${c.marks_obtained} / ${c.max_marks}`,state:'recorded'}
}
export function matrixPage(rows,page,size=25){
 const count=Array.isArray(rows)?rows.length:0
 const pages=Math.max(1,Math.ceil(count/size)),current=Math.min(pages,Math.max(1,Number.isInteger(page)?page:1))
 return {page:current,pages,rows:(rows||[]).slice((current-1)*size,current*size)}
}
