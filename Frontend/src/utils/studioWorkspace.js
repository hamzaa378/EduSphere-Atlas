/* Web Studio multi-file project composition. Safe flat file names only. */
const MAX_FILES=12
const MAX_FILE_BYTES=40000
const MAX_TOTAL_BYTES=120000
const NAME=/^[A-Za-z_][A-Za-z0-9_.-]{0,48}\.(?:html|css|scss|js|ts|jsx|tsx|vue|svelte|astro|json|svg|md|yaml|yml|xml|sql|graphql|gql|rs|kt|sh|toml|py)$/
const bytes=value=>new TextEncoder().encode(value).length
export function validateWebFiles(files){
 if(!files||Array.isArray(files)||typeof files!=='object')throw new Error('Invalid web project.')
 const entries=Object.entries(files)
 if(entries.length>MAX_FILES||!Object.hasOwn(files,'index.html'))throw new Error('Web project requires index.html and at most twelve files.')
 const seen=new Set();let total=0
 for(const [name,source] of entries){
  if(!NAME.test(name)||name.includes('..')||seen.has(name.toLowerCase())||typeof source!=='string')throw new Error('Invalid or duplicate web file name.')
  seen.add(name.toLowerCase())
  const size=bytes(source);total+=size
  if(size>MAX_FILE_BYTES)throw new Error('A web file cannot exceed 40 KB.')
 }
 if(total>MAX_TOTAL_BYTES)throw new Error('Combined web project exceeds 120 KB.')
 return true
}
export function assembleWebFiles(files){
 validateWebFiles(files)
 const contents=Object.entries(files).sort(([a],[b])=>a.localeCompare(b))
 const html=[files['index.html']],css=[],js=[],uncompiled=[]
 for(const [name,source] of contents){
  if(name==='index.html')continue
  if(name.endsWith('.html'))html.push(source)
  else if(name.endsWith('.css'))css.push(source)
  else if(name.endsWith('.js'))js.push(source)
  else if(/\.(?:md|yaml|yml|xml|sql|graphql|gql|toml)$/.test(name)){/* Reference data only: not executed in the preview. */}
  else if(source.trim())uncompiled.push(name)
 }
 return {html:html.join('\n'),css:css.join('\n'),js:js.join('\n;\n'),uncompiled}
}
