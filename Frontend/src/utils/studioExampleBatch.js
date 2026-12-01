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

// Sequential, bounded scheduling. Stopping is cooperative: the in-flight judge
// request finishes, but no additional case is dispatched. Stale results never publish.
export async function runExampleBatch(examples,{execute,onResult,current,shouldStop=()=>false,onlyIndex=null}){
 if(!Array.isArray(examples)||examples.length<1||examples.length>3)throw Error('Choose one to three local examples.')
 if(onlyIndex!==null&&(!Number.isInteger(onlyIndex)||onlyIndex<0||onlyIndex>=examples.length))throw Error('Invalid example selection.')
 const indices=onlyIndex===null?examples.map((_,i)=>i):[onlyIndex]
 let completed=0
 for(const i of indices){
  if(!current())return {reason:'stale',completed}
  if(shouldStop())return {reason:'stopped',completed}
  const response=await execute(examples[i],i)
  if(!current())return {reason:'stale',completed}
  onResult(response,examples[i],i)
  completed++
  if(response?.status==='unavailable'||!response?.status)return {reason:'unavailable',completed}
 }
 return {reason:'completed',completed}
}
