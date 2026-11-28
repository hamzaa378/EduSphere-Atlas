/* Small, deterministic VS Code-style editing gestures for plain textareas.
 * Never evaluates code or inserts source as HTML. The parent owns undo/history. */
const VOID_TAGS=new Set(['area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'])
const JS_FAMILY=new Set(['javascript','typescript','jsx','tsx','java','c','cpp','go','php','css','scss','svelte','vue','astro'])
const PY_FAMILY=new Set(['python','ruby','perl'])
const PAIRS={'(':')','[':']','{':'}','"':'"',"'":"'",'`':'`'}
const CLOSERS=new Set(Object.values(PAIRS))
const indentOf=s=>(s.match(/^[ \t]*/)||[''])[0]
const lineStart=(s,i)=>s.lastIndexOf('\n',i-1)+1
const tabWidth=value=>value===2?2:4
function stripIndent(line,width){
 if(line.startsWith('\t'))return {line:line.slice(1),removed:1}
 const amount=Math.min((line.match(/^ */)||[''])[0].length,width)
 return {line:line.slice(amount),removed:amount}
}
function shouldIndent(before,lang){
 const s=before.trimEnd()
 if(!s)return false
 if(lang==='python')return /:\s*(?:#.*)?$/.test(s)
 if(['html','vue','svelte','astro'].includes(lang)){
  const m=/<([A-Za-z][\w:-]*)\b(?:[^>"']|"[^"]*"|'[^']*')*>\s*$/.exec(s)
  return !!m&&!VOID_TAGS.has(m[1].toLowerCase())&&!/\/\s*>\s*$/.test(s)
 }
 if(['css','scss'].includes(lang))return /\{\s*$/.test(s)
 return /[\{\[(]\s*$/.test(s)
}
function changeLines(source,start,end,width,outdent){
 const begin=lineStart(source,start)
 const last=end>start&&source[end-1]==='\n'?end-1:end
 const found=source.indexOf('\n',last)
 const finish=found<0?source.length:found
 const lines=source.slice(begin,finish).split('\n')
 let delta=0
 const output=lines.map(line=>{
  if(outdent){const step=stripIndent(line,width);delta-=step.removed;return step.line}
  delta+=width;return ' '.repeat(width)+line
 }).join('\n')
 return {text:source.slice(0,begin)+output+source.slice(finish),start:begin,end:finish+delta}
}
function duplicateLines(source,start,end){
 const begin=lineStart(source,start)
 const last=end>start&&source[end-1]==='\n'?end-1:end
 const lineEnd=source.indexOf('\n',last)
 const finish=lineEnd<0?source.length:lineEnd
 const block=source.slice(begin,finish)
 const insertion='\n'+block
 const point=finish
 const updated=source.slice(0,point)+insertion+source.slice(point)
 const delta=insertion.length
 return {text:updated,start:start+delta,end:end+delta}
}
function commentLines(source,start,end,language){
 const begin=lineStart(source,start)
 const last=end>start&&source[end-1]==='\n'?end-1:end
 const next=source.indexOf('\n',last),finish=next<0?source.length:next
 const block=source.slice(begin,finish)
 if(['html','vue','astro','svelte'].includes(language)||['css','scss'].includes(language)){
  const open=['css','scss'].includes(language)?'/*':'<!--'
  const close=['css','scss'].includes(language)?'*/':'-->'
  const wrapped=block.startsWith(open)&&block.endsWith(close)?block.slice(open.length,-close.length):open+block+close
  return {text:source.slice(0,begin)+wrapped+source.slice(finish),start:begin,end:begin+wrapped.length}
 }
 const prefix=PY_FAMILY.has(language)?'#':'//'
 const lines=block.split('\n')
 const commented=lines.filter(x=>x.trim()).every(line=>line.trimStart().startsWith(prefix))
 const changed=lines.map(line=>{
  if(!line.trim())return line
  const lead=indentOf(line),tail=line.slice(lead.length)
  if(commented)return lead+tail.slice(prefix.length).replace(/^ /,'')
  return lead+prefix+' '+tail
 }).join('\n')
 return {text:source.slice(0,begin)+changed+source.slice(finish),start:begin,end:begin+changed.length}
}
/** Return null for browser-native keys, otherwise new {text,start,end}.
 * Supported: Enter auto-indent, Tab / Shift+Tab, Ctrl+[ / Ctrl+], Ctrl+/, 
 * Alt+Shift+ArrowDown duplicate, pairs, Backspace smart outdent and closing-brace outdent. */
export function editCodeWithKey(source,key,start,end,language='python',options={}){
 if(typeof source!=='string'||!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<start||end>source.length)return null
 const width=tabWidth(options.indentSize),ctrl=!!options.ctrlKey||!!options.metaKey
 if(ctrl&&key==='/')return commentLines(source,start,end,language)
 if(options.altKey&&options.shiftKey&&key==='ArrowDown')return duplicateLines(source,start,end)
 if(key==='Tab'||(ctrl&&(key===']'||key==='['))){
  const backward=!!options.shiftKey||key==='['
  if(start!==end&&source.slice(start,end).includes('\n')||backward||key!=='Tab'){
   if(backward&&start===end){
    const begin=lineStart(source,start),last=source.indexOf('\n',begin)
    const finish=last<0?source.length:last
    const step=stripIndent(source.slice(begin,finish),width)
    if(!step.removed)return {text:source,start,end}
    const result=source.slice(0,begin)+step.line+source.slice(finish),pos=Math.max(begin,start-step.removed)
    return {text:result,start:pos,end:pos}
   }
   return changeLines(source,start,end,width,backward)
  }
  const col=start-lineStart(source,start)
  const amount=width-col%width
  return {text:source.slice(0,start)+' '.repeat(amount)+source.slice(end),start:start+amount,end:start+amount}
 }
 if(key==='Enter'&&!ctrl&&!options.altKey){
  const before=source.slice(lineStart(source,start),start),after=source.slice(end)
  const base=indentOf(before),extra=shouldIndent(before,language)?' '.repeat(width):''
  if(extra&&/^[}\]]/.test(after)&&language!=='python'&&!['html','vue','svelte','astro'].includes(language)){
   const insert='\n'+base+extra+'\n'+base,pos=start+1+base.length+extra.length
   return {text:source.slice(0,start)+insert+after,start:pos,end:pos}
  }
  const insert='\n'+base+extra,pos=start+insert.length
  return {text:source.slice(0,start)+insert+after,start:pos,end:pos}
 }
 if(key==='Backspace'&&start===end&&!ctrl&&!options.altKey){
  const before=source.slice(lineStart(source,start),start)
  if(before.length>=2&&/^ +$/.test(before)){
   const amount=before.length%width||width
   return {text:source.slice(0,start-amount)+source.slice(end),start:start-amount,end:start-amount}
  }
 }
 if(key==='}'&&start===end&&!ctrl&&!options.altKey&&!['python','html','vue','svelte','astro'].includes(language)){
  const begin=lineStart(source,start),before=source.slice(begin,start)
  if(before.length>=width&&/^ +$/.test(before)){
   const step=stripIndent(before,width)
   return {text:source.slice(0,begin)+step.line+'}'+source.slice(end),start:begin+step.line.length+1,end:begin+step.line.length+1}
  }
 }
 if(!ctrl&&!options.altKey&&CLOSERS.has(key)&&start===end&&source[start]===key){
  return {text:source,start:start+1,end:start+1}
 }
 if(!ctrl&&!options.altKey&&Object.hasOwn(PAIRS,key)){
  const before=source[start-1]||'',after=source[end]||''
  // Single quotes in words and quotes in already quoted code use native insertion.
  if((key==="'"||key==='"'||key==='`')&&start===end&&(/[\w\\]/.test(before)||/\w/.test(after)))return null
  const selected=source.slice(start,end),open=key,close=PAIRS[key]
  const replacement=open+selected+close
  const caret=start+1
  return {text:source.slice(0,start)+replacement+source.slice(end),start:caret,end:caret+selected.length}
 }
 if(key==='>'&&['html','vue','svelte','astro'].includes(language)&&start===end&&!ctrl&&!options.altKey){
  const before=source.slice(lineStart(source,start),start)
  const m=/<([A-Za-z][\w:-]*)(?:\s[^<>]*)?$/.exec(before)
  if(m&&!VOID_TAGS.has(m[1].toLowerCase())&&!/\/\s*$/.test(before)){
   const insert='></'+m[1]+'>'
   return {text:source.slice(0,start)+insert+source.slice(end),start:start+1,end:start+1}
  }
 }
 return null
}
