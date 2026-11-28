// Safe plain-text authoring controls. Never interprets HTML or executes user content.
const presets={heading:'## Topic\n',bullets:'- First point\n- Second point\n',code:'```python\n# Example code\n```\n',formula:'Formula: (a + b) / c\n',hint:'Hint: Describe the next step without revealing the answer.\n'}
export function insertAuthoringSnippet(text,kind,start=null,end=null){
 const original=String(text??'').slice(0,16000),snippet=presets[kind]
 if(!snippet)return original
 const left=Number.isSafeInteger(start)?Math.max(0,Math.min(start,original.length)):original.length
 const right=Number.isSafeInteger(end)?Math.max(left,Math.min(end,original.length)):left
 return (original.slice(0,left)+snippet+original.slice(right)).slice(0,16000)
}
export const authorSnippets=Object.entries(presets).map(([key,snippet])=>({key,label:key[0].toUpperCase()+key.slice(1)}))
export function previewBlocks(text){
 const source=String(text??'').slice(0,16000).replace(/\r\n?/g,'\n')
 const lines=source.split('\n'),blocks=[];let code=[];let fenced=false
 for(const line of lines){
  if(line.trim().startsWith('```')){if(fenced){blocks.push({type:'code',text:code.join('\n')});code=[];fenced=false}else fenced=true;continue}
  if(fenced){code.push(line);continue}
  if(line.startsWith('## '))blocks.push({type:'heading',text:line.slice(3)})
  else if(/^[-*] /.test(line))blocks.push({type:'bullet',text:line.slice(2)})
  else if(line.trim())blocks.push({type:'paragraph',text:line})
 }
 if(fenced&&code.length)blocks.push({type:'code',text:code.join('\n')})
 return blocks.slice(0,200)
}
export function validateCodingSamples(tests,{requirePublic=true}={}){
 if(!Array.isArray(tests)||!tests.length||tests.length>20)return ['Provide 1–20 test cases.']
 const errors=[],seen=new Set();let publicCount=0
 for(const [i,t] of tests.entries()){
  const input=String(t?.input??'');const expected=String(t?.expected_output??'')
  if(!expected.trim())errors.push(`Test ${i+1} needs expected output.`)
  const signature=input.replace(/\r\n?/g,'\n')
  if(seen.has(signature))errors.push(`Test ${i+1} repeats an earlier input.`)
  seen.add(signature)
  if(!t.hidden)publicCount++
  if(input.length>10000||expected.length>10000)errors.push(`Test ${i+1} exceeds the editor limit.`)
 }
 if(requirePublic && !publicCount)errors.push('Add at least one public sample to explain the expected input and output.')
 return errors
}
