import { outputMatches } from './outputComparison.js'
export function snapshotExamples(cases){
 if(!Array.isArray(cases)||cases.length<1||cases.length>3)throw Error('Choose one to three local examples.')
 return cases.map((item,i)=>{
  const input=String(item.input??''),expected_output=String(item.expected??'')
  if([input,expected_output].some(v=>new TextEncoder().encode(v).length>4096))throw Error(`Example ${i+1} exceeds 4096 bytes.`)
  const comparison=item.comparison||'exact'
  if(!['exact','tokens','unordered_tokens','numeric'].includes(comparison))throw Error('Invalid comparison mode.')
  return {input,expected_output,comparison}
 })
}
export function exampleVerdict(response,spec){
 const status=response?.status||'unavailable'
 return status==='success'?(outputMatches(response.stdout,spec)?'pass':'mismatch'):'execution-error'
}
