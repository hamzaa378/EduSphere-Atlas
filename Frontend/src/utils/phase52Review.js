// Numeric IDs are supplied by authorized assignment history, not free-form inputs.
export function groupVersions(rows, assignmentId) {
  const groups = new Map()
  for (const r of rows) {
    if (String(r.assignment_id) !== String(assignmentId)) continue
    const id = String(r.student_id)
    if (!Number.isSafeInteger(Number(id)) || Number(id)<=0 || !Number.isSafeInteger(Number(r.submission_id)) || Number(r.submission_id)<=0 || !Number.isSafeInteger(Number(r.submission_version)) || Number(r.submission_version)<=0) continue
    if (!groups.has(id)) groups.set(id, [])
    groups.get(id).push(r)
  }
  return [...groups].map(([student, versions]) => ({student, versions: [...versions].sort((a,b)=>Number(b.submission_version)-Number(a.submission_version)||Number(b.submission_id)-Number(a.submission_id))}))
}
export function latestRows(rows, assignmentId) {
  return groupVersions(rows, assignmentId).map(g=>g.versions[0])
}
export function comparablePair(group, first, second) {
  return !!group && String(first)!==String(second) && [first,second].every(id=>group.versions.some(r=>String(r.submission_id)===String(id)))
}
// Linear prefix/suffix comparison, not an edit distance or plagiarism score.
export function summarizeText(a,b) {
  if (typeof a!=='string'||typeof b!=='string') return null
  const x=a.split('\n'), y=b.split('\n'); let prefix=0, suffix=0
  while(prefix<Math.min(x.length,y.length)&&x[prefix]===y[prefix])prefix++
  while(suffix<Math.min(x.length,y.length)-prefix&&x[x.length-1-suffix]===y[y.length-1-suffix])suffix++
  return {identical:a===b, prefix, suffix, oldMiddle:x.length-prefix-suffix, newMiddle:y.length-prefix-suffix}
}

// Bounded line-level LCS. No network, no HTML rendering, no similarity scoring.
export function lineDiff(a,b) {
  if(typeof a!=='string'||typeof b!=='string'||a.length+b.length>80000)return null
  const x=a.split('\n'),y=b.split('\n');if(x.length>400||y.length>400)return null
  const dp=Array.from({length:x.length+1},()=>new Uint16Array(y.length+1))
  for(let i=x.length-1;i>=0;i--)for(let j=y.length-1;j>=0;j--)dp[i][j]=x[i]===y[j]?1+dp[i+1][j+1]:Math.max(dp[i+1][j],dp[i][j+1])
  const rows=[];let i=0,j=0
  while(i<x.length||j<y.length){
    if(i<x.length&&j<y.length&&x[i]===y[j]){rows.push({kind:'SAME',oldLine:i+1,newLine:j+1,text:x[i]});i++;j++}
    else if(i<x.length&&(j===y.length||dp[i+1][j]>=dp[i][j+1])){rows.push({kind:'REMOVED',oldLine:i+1,newLine:null,text:x[i++]})}
    else{rows.push({kind:'ADDED',oldLine:null,newLine:j+1,text:y[j++]})}
  }
  return rows
}
