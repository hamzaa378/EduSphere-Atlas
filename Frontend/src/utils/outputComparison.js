// Client-side public sample hint only; the isolated judge remains authoritative.
export const comparisonLabels={exact:'Exact text (ignore final newline)',tokens:'Ignore whitespace differences',unordered_tokens:'Order-independent tokens (duplicates count)',numeric:'Numeric tolerance'}
const normalize=value=>value.replace(/\r\n/g,'\n').replace(/\n+$/,'')
const tokens=value=>value.trim().split(/\s+/).filter(Boolean)
const numeric=/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/
export function outputMatches(actual,spec){
 if(typeof actual!=='string'||!spec||typeof spec.expected_output!=='string')return false
 const mode=spec.comparison||'exact', candidates=[spec.expected_output,...(spec.accepted_outputs||[])]
 return candidates.some(expected=>{
  if(typeof expected!=='string')return false
  if(mode==='exact')return normalize(actual)===normalize(expected)
  const a=tokens(actual),b=tokens(expected)
  if(a.length!==b.length)return false
  if(mode==='tokens')return a.every((x,i)=>x===b[i])
  if(mode==='unordered_tokens'){a.sort();b.sort();return a.every((x,i)=>x===b[i])}
  if(mode!=='numeric'||!a.length)return false
  const abs=spec.absolute_tolerance??1e-6,rel=spec.relative_tolerance??1e-6
  if(![abs,rel].every(v=>typeof v==='number'&&v>=0&&v<=0.1&&(v===0||v>=1e-12)))return false
  const parse=t=>{const v=Number(t);return t.length<=128&&numeric.test(t)&&Number.isFinite(v)&&Math.abs(v)<=1e100&&!(v===0&&/[1-9]/.test(t.split(/[eE]/)[0]))?v:NaN}
  return a.every((x,i)=>{const p=parse(x),q=parse(b[i]);return Number.isFinite(p)&&Number.isFinite(q)&&Math.abs(p-q)<=Math.max(abs,rel*Math.max(Math.abs(p),Math.abs(q)))})
 })
}
