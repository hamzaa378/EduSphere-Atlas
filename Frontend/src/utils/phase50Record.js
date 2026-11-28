// Only explicitly projected published-record fields, no local caching or network access.
export const recordColumns = ['semester_name','academic_year','course_code','course_name','section_code','credits','grade_code','grade_point','published_at','enrollment_status']
export function filterAcademicRecords(records, {query='',semester=''}={}) {
  const q = String(query).trim().toLocaleLowerCase()
  return (Array.isArray(records)?records:[]).filter(r => r && (!semester || String(r.semester_id)===String(semester)) &&
    (!q || ['course_code','course_name','semester_name','academic_year','section_code','grade_code'].some(k=>String(r[k]??'').toLocaleLowerCase().includes(q))))
}
export function recordCsvCell(value) {
  let text = String(value??'').replace(/[\u0000-\u001f\u007f]/g,' ')
  if (/^[\s\uFEFF]*[=+\-@]/u.test(text)) text="'"+text
  return '"'+text.replaceAll('"','""')+'"'
}
export function academicRecordCsv(records) {
  if (!Array.isArray(records) || records.length>1000) throw new Error('Academic record exceeds export limit.')
  const rows=[['Informational published grade record; not an official transcript', ...Array(9).fill('')],recordColumns]
  for (const record of records) rows.push(recordColumns.map(k=>record[k]))
  return '\uFEFF'+rows.map(r=>r.map(recordCsvCell).join(',')).join('\r\n')+'\r\n'
}

// Standalone private print document. No scripts, external resources or user-controlled markup.
const htmlText = value => String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export function printableAcademicRecord(student,records,total) {
  if(!student||!Array.isArray(records)||records.length>1000||!Number.isSafeInteger(total)||total<records.length||total>1000)throw new Error('Invalid academic record export.')
  const cols=['semester_name','academic_year','course_code','course_name','section_code','credits','grade_code','grade_point']
  const labels=['Semester','Year','Course','Course name','Section','Credits','Grade','Grade point']
  return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Informational grade record</title><style>body{font:14px system-ui,sans-serif;max-width:1100px;margin:32px auto;padding:16px;color:#172033}table{width:100%;border-collapse:collapse}td,th{padding:7px;border:1px solid #999;text-align:left;overflow-wrap:anywhere}thead{display:table-header-group}tr{break-inside:avoid}@media print{body{margin:0;padding:0;font-size:10pt}}</style></head><body><h1>EduSphere Atlas — Informational grade record</h1><p><strong>Not an official transcript or graduation decision.</strong> Private academic data. Published attempts only, including repeats. Credits are graded-attempt credits, not earned credits.</p><p>'+htmlText(student.student_name)+' · '+htmlText(student.admission_no)+' · '+htmlText(student.program_name)+'</p><p>Filtered export: '+records.length+' of '+total+' published records. Print using your browser.</p><table><thead><tr>'+labels.map(s=>'<th scope="col">'+s+'</th>').join('')+'</tr></thead><tbody>'+records.map(r=>'<tr>'+cols.map(k=>'<td>'+htmlText(r[k])+'</td>').join('')+'</tr>').join('')+'</tbody></table></body></html>'
}
