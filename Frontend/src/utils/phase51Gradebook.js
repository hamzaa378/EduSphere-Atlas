// A recorded zero is not missing. These filters do not calculate official grades.
export function missingCells(row) {
  return Array.isArray(row?.components) ? row.components.filter(c=>c.has_mark===false).length : 0
}
export function filterGradeRows(rows, mode='ALL', component='', order='ID') {
  return (Array.isArray(rows)?rows:[]).filter(row=>{
    if(mode==='MISSING'&&!missingCells(row))return false
    if(mode==='RECORDED'&&(!row.components?.length||missingCells(row)))return false
    if(mode==='NO_MARKS'&&(!row.components?.length||row.components.some(c=>c.has_mark===true)))return false
    if(component&&!row.components?.some(c=>String(c.component_id)===String(component)&&c.has_mark===false))return false
    return true
  }).sort((a,b)=>(order==='MISSING'?missingCells(b)-missingCells(a):0)||Number(a.enrollment_id)-Number(b.enrollment_id))
}
