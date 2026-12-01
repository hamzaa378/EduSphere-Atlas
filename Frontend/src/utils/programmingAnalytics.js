import { csvCell } from './learningExplorer.js'

export function programmingRows(report, section, kind) {
  if (!['weekly','languages'].includes(section)) throw new Error('Unknown programming report section.')
  return (report?.[section] || []).filter(row => kind === 'ALL' || row.kind === kind)
}
export function programmingColumns(section) {
  if (!['weekly','languages'].includes(section)) throw new Error('Unknown programming report section.')
  return [[section==='weekly'?'week':'language',section==='weekly'?'ISO week':'Language'],['kind','Scope'],['versions','Submitted versions'],['graded','Recorded GRADED'],['compile_error','Recorded compile errors'],['unclassified','Unclassified'],['compile_error_percent','Compile-error %'],['suppressed','Small-group suppression']]
}
export function programmingCsv(report, section, kind) {
  const columns=programmingColumns(section)
  const rows=programmingRows(report,section,kind)
  return '\uFEFF'+[
    ['Offering',report.offering_id,'Section',section,'Scope',kind,'Window days',report.window_days,'Truncated',Boolean(report.truncated?.[section])],
    ['Definition',report.note],columns.map(([,label])=>label),
    ...rows.map(row=>columns.map(([key])=>row.suppressed && ['graded','compile_error','unclassified','compile_error_percent'].includes(key)?null:row[key]))
  ].map(row=>row.map(csvCell).join(',')).join('\r\n')+'\r\n'
}
export function outcomePercent(value) {
  if(value==null || typeof value!=='number' || !Number.isFinite(value) || value<0 || value>100) return '—'
  return `${value.toFixed(1)}%`
}
