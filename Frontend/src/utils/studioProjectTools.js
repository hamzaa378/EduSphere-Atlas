import {validateWebFiles} from './studioWorkspace.js'
import {snapshotExamples} from './studioExampleBatch.js'
const bytes = value => new TextEncoder().encode(value).length
const plain = value => value!==null && typeof value==='object' && !Array.isArray(value)
// Validate complete candidate before touching the editor. index.html is the entry point.
export function changeWebFile(files,from,to,{copy=false}={}){
 validateWebFiles(files)
 if(!Object.hasOwn(files,from)||typeof to!=='string'||!to||from===to)throw Error('Choose a new file name.')
 if(!copy&&from==='index.html')throw Error('The project entry point cannot be renamed.')
 if(Object.keys(files).some(name=>name.toLowerCase()===to.toLowerCase()&&(copy||name!==from)))throw Error('A file with this name already exists.')
 const candidate=Object.fromEntries(Object.entries(files).filter(([name])=>copy||name!==from))
 Object.defineProperty(candidate,to,{value:files[from],enumerable:true,configurable:true,writable:true})
 validateWebFiles(candidate)
 return candidate
}
function pattern(query,caseSensitive){
 if(typeof query!=='string'||!query||query.length>100)throw Error('Enter a search of 1–100 characters.')
 // Literal only. Unicode-aware matching keeps the original offsets even when case folding changes length.
 return new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),caseSensitive?'gu':'giu')
}
export function searchWebProject(files,query,{caseSensitive=false}={}){
 validateWebFiles(files)
 const re=pattern(query,caseSensitive),matches=[]
 for(const [file,source] of Object.entries(files).sort(([a],[b])=>a.localeCompare(b))){
  for(const match of source.matchAll(re)){
   if(matches.length===500)throw Error('More than 500 matches; narrow your search.')
   const start=match.index,end=start+match[0].length
   const line=source.slice(0,start).split('\n').length
   const column=start-source.slice(0,start).lastIndexOf('\n')
   matches.push({file,start,end,line,column})
  }
 }
 return matches
}
export function replaceWebProject(files,query,replacement,options={}){
 if(typeof replacement!=='string'||replacement.length>1000)throw Error('Replacement exceeds 1,000 characters.')
 const matches=searchWebProject(files,query,options),candidate={...files}
 // Reverse original offsets; replacement is literal, not a regex substitution.
 for(const m of [...matches].reverse())candidate[m.file]=candidate[m.file].slice(0,m.start)+replacement+candidate[m.file].slice(m.end)
 validateWebFiles(candidate)
 return {files:candidate,count:matches.length,fileCount:new Set(matches.map(m=>m.file)).size}
}
export const EXAMPLE_FORMAT='EDUSPHERE_STUDIO_EXAMPLES_V1'
export function validateLocalSuite(cases){
 if(!Array.isArray(cases)||cases.some(item=>!plain(item)||Object.keys(item).some(k=>!['input','expected','comparison'].includes(k))||typeof item.input!=='string'||typeof item.expected!=='string'||!['exact','tokens','unordered_tokens','numeric'].includes(item.comparison)))throw Error('Invalid example suite.')
 return snapshotExamples(cases).map(c=>({input:c.input,expected:c.expected_output,comparison:c.comparison}))
}
export function exportLocalSuite(cases){return JSON.stringify({format:EXAMPLE_FORMAT,cases:validateLocalSuite(cases)},null,2)}
export function importLocalSuite(text){
 if(typeof text!=='string'||bytes(text)>160000)throw Error('Example import exceeds 160 KB.')
 const data=JSON.parse(text)
 if(!plain(data)||data.format!==EXAMPLE_FORMAT||Object.keys(data).some(k=>!['format','cases'].includes(k)))throw Error('Not an EduSphere local example suite.')
 return validateLocalSuite(data.cases)
}
// A request may complete after edits, a different account, or unmount. Never apply stale results.
export function studioRequestGate(readEpoch,readGeneration){
 const epoch=readEpoch(),generation=readGeneration()
 return ()=>epoch===readEpoch()&&generation===readGeneration()
}
