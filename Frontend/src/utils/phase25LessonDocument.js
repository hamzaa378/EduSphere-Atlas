// EduSphere lesson text v1. No HTML or Markdown HTML rendering. Vue displays
// every segment as text, and links only after strict external URL validation.
import {safeExternalUrl} from './safeLinks.js'
export const MAX_LESSON_CHARS=4000
export const lessonTools=[
 {key:'heading',label:'Heading',template:'## Section heading\n'},
 {key:'bold',label:'Bold',template:'**important text**'},
 {key:'italic',label:'Italic',template:'*emphasis*'},
 {key:'list',label:'List',template:'- First item\n- Second item\n'},
 {key:'numbered',label:'Steps',template:'1. First step\n2. Next step\n'},
 {key:'quote',label:'Quote',template:'> Key concept\n'},
 {key:'table',label:'Table',template:'| Concept | Explanation |\n| --- | --- |\n| Example | Meaning |\n'},
 {key:'code',label:'Code',template:'```python\nprint("Hello")\n```\n'},
 {key:'math',label:'Equation',template:'$$\na^2 + b^2 = c^2\n$$\n'},
 {key:'link',label:'Link',template:'[Reading](https://example.org/)'}
]
export function insertLessonTool(text,kind,start=null,end=null){
 const src=String(text??'').slice(0,MAX_LESSON_CHARS)
 const tool=lessonTools.find(t=>t.key===kind)
 if(!tool)return src
 const a=Number.isInteger(start)?Math.max(0,Math.min(start,src.length)):src.length
 const b=Number.isInteger(end)?Math.max(a,Math.min(end,src.length)):a
 if(src.length-(b-a)+tool.template.length>MAX_LESSON_CHARS)throw Error('Lesson exceeds 4000 characters.')
 return {text:src.slice(0,a)+tool.template+src.slice(b),caret:a+tool.template.length}
}
export function lessonInline(source){
 const text=String(source??'').slice(0,MAX_LESSON_CHARS),parts=[]
 // Non-recursive bounded lexer: no HTML, JS URLs, images or arbitrary syntax.
 const re=/\[([^\]\n]{1,100})\]\(([^)\s]{1,500})\)|\*\*([^*\n]{1,200})\*\*|(?<!\*)\*([^*\n]{1,200})\*(?!\*)|`([^`\n]{1,300})`/g
 let offset=0,match
 while((match=re.exec(text))!==null&&parts.length<120){
  if(match.index>offset)parts.push({kind:'text',text:text.slice(offset,match.index)})
  if(match[1]){
   const href=safeExternalUrl(match[2]);parts.push(href?{kind:'link',text:match[1],href}:{kind:'text',text:match[0]})
  }else if(match[3])parts.push({kind:'bold',text:match[3]})
  else if(match[4])parts.push({kind:'italic',text:match[4]})
  else parts.push({kind:'code',text:match[5]})
  offset=re.lastIndex
 }
 if(offset<text.length)parts.push({kind:'text',text:text.slice(offset)})
 return parts
}
export function lessonDocument(raw){
 const text=String(raw??'').slice(0,MAX_LESSON_CHARS).replace(/\r\n?/g,'\n')
 const result=[];let mode='',held=[]
 function flush(){if(mode){result.push({kind:mode,text:held.join('\n')});held=[];mode=''}}
 for(const line of text.split('\n')){
  if(line.trim().startsWith('```')){if(mode==='code')flush();else {flush();mode='code'};continue}
  if(line.trim()==='$$'){if(mode==='equation')flush();else{flush();mode='equation'};continue}
  if(mode){held.push(line);continue}
  if(!line.trim())continue
  if(/^\s*\|/.test(line) && /\|\s*$/.test(line)){
   const cells=line.trim().slice(1,-1).split('|').map(x=>x.trim())
   if(cells.length>=2&&cells.length<=8){
    if(cells.every(x=>/^:?-{3,}:?$/.test(x)))continue
    const previous=result[result.length-1]
    if(previous?.kind==='table'&&previous.rows[0].length===cells.length&&previous.rows.length<50)previous.rows.push(cells)
    else result.push({kind:'table',rows:[cells]})
    continue
   }
  }
  const h=line.match(/^(#{1,3})\s+(.+)$/)
  const ul=line.match(/^\s*[-*]\s+(.+)$/)
  const ol=line.match(/^\s*(\d{1,3})\.\s+(.+)$/)
  if(h)result.push({kind:'heading',level:h[1].length,parts:lessonInline(h[2])})
  else if(ul)result.push({kind:'bullet',parts:lessonInline(ul[1])})
  else if(ol)result.push({kind:'number',number:Number(ol[1]),parts:lessonInline(ol[2])})
  else if(/^>\s?/.test(line))result.push({kind:'quote',parts:lessonInline(line.replace(/^>\s?/,''))})
  else result.push({kind:'paragraph',parts:lessonInline(line)})
  if(result.length>=250)break
 }
 flush()
 return result.slice(0,250)
}
export function lessonWordCount(raw){return (String(raw??'').trim().match(/\S+/g)||[]).length}
