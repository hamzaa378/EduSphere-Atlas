// Only parse the bounded, server-generated verdict-v1 suffix. Older notes are
// displayed unchanged; do not infer a classification from prose or marks.
const keys=['pass','wrong_output','runtime_error','time_limit','output_limit','compile_error']
const labels=['Passed','Wrong output','Runtime error','Time limit','Output limit','Compilation error']
const pattern=/\[verdict-v1: pass=(\d{1,2}), wrong_output=(\d{1,2}), runtime_error=(\d{1,2}), time_limit=(\d{1,2}), output_limit=(\d{1,2}), compile_error=(\d{1,2})\]$/
export function verdictSummary(note){
  if(typeof note!=='string')return {note:'',counts:null,description:''}
  const match=pattern.exec(note)
  if(!match)return {note,counts:null,description:''}
  const values=match.slice(1).map(Number),total=values.reduce((a,b)=>a+b,0)
  if(total<1||total>20||(values[5]&&values[5]!==total))return {note,counts:null,description:''}
  const counts=Object.fromEntries(keys.map((key,i)=>[key,values[i]]))
  return {note:note.slice(0,match.index).trimEnd(),counts,description:labels.map((label,i)=>`${label}: ${values[i]}`).join(' · ')}
}
