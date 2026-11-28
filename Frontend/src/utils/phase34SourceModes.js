/**
 * Source-only formats in Web Studio. These entries MUST NOT be forwarded to
 * the authenticated Docker judge or executed as browser scripts.
 * Markdown is rendered through an escaped, deliberately limited subset.
 */
export const EXTRA_WEB_MODES = Object.freeze([
 {id:'markdown',name:'Markdown document (preview)',ext:'md',preview:true},
 {id:'yaml',name:'YAML configuration (source)',ext:'yaml',preview:false},
 {id:'xml',name:'XML document (source)',ext:'xml',preview:false},
 {id:'sql',name:'SQL (source only)',ext:'sql',preview:false},
 {id:'graphql',name:'GraphQL (source only)',ext:'graphql',preview:false},
 {id:'rust',name:'Rust (source only)',ext:'rs',preview:false},
 {id:'kotlin',name:'Kotlin (source only)',ext:'kt',preview:false},
 {id:'shell',name:'Shell script (source only)',ext:'sh',preview:false},
 {id:'toml',name:'TOML configuration (source)',ext:'toml',preview:false},
 {id:'python-source',name:'Python source (use compiler for execution)',ext:'py',preview:false},
])
export const EXTRA_WEB_SOURCES = Object.freeze({
 markdown:'# Course notes\n\nWrite **bold text**, *emphasis*, and `inline code`.\n\n- First item\n- Second item\n\n```python\nprint("This code is displayed, not executed")\n```\n',
 yaml:'title: EduSphere course\nstatus: draft\ntags:\n  - learning\n  - practice\n',
 xml:'<?xml version="1.0" encoding="UTF-8"?>\n<course><title>EduSphere</title></course>\n',
 sql:'-- Editing only: SQL is never executed against Oracle here.\nSELECT course_id, title FROM course;\n',
 graphql:'query CourseList {\n  courses { id title }\n}\n',
 rust:'fn main() {\n    println!("Hello from Rust");\n}\n',
 kotlin:'fun main() {\n    println("Hello from Kotlin")\n}\n',
 shell:'#!/bin/sh\nprintf "Hello from shell\\n"\n',
 toml:'title = "EduSphere"\n[project]\ntype = "source-only"\n',
 'python-source':'print("Use the Python 3 console workspace to run this code")\n',
})
const escapeHtml=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;')
function safeInline(value){
 // Escape before formatting. Never admit raw HTML, event handlers or arbitrary schemes.
 let line=escapeHtml(value)
 line=line.replace(/`([^`\n]{1,200})`/g,'<code>$1</code>')
 line=line.replace(/\*\*([^*\n]{1,300})\*\*/g,'<strong>$1</strong>')
 line=line.replace(/\*([^*\n]{1,300})\*/g,'<em>$1</em>')
 // External links deliberately remain visible text, not clickable links, inside preview.
 return line
}
/** Render a safe, non-executing, bounded Markdown subset for sandboxed srcdoc. */
export function renderMarkdownPreview(source){
 if(typeof source!=='string'||source.length>40000)throw new Error('Markdown source exceeds the 40,000 character limit.')
 const rows=source.replace(/\r\n?/g,'\n').split('\n')
 const blocks=[];let list=[];let code=[];let inCode=false
 const flush=()=>{if(list.length){blocks.push('<ul>'+list.map(s=>'<li>'+safeInline(s)+'</li>').join('')+'</ul>');list=[]}}
 for(const row of rows){
  if(/^```/.test(row)){
   flush()
   if(inCode){blocks.push('<pre><code>'+escapeHtml(code.join('\n'))+'</code></pre>');code=[];inCode=false}
   else{inCode=true;code=[]}
   continue
  }
  if(inCode){code.push(row);continue}
  if(!row.trim()){flush();continue}
  const item=row.match(/^\s{0,3}[-*+]\s+(.+)$/)
  if(item){list.push(item[1]);continue}
  flush()
  const heading=row.match(/^(#{1,6})\s+(.+)$/)
  if(heading){const level=heading[1].length;blocks.push(`<h${level}>${safeInline(heading[2])}</h${level}>`)}
  else if(/^>\s?/.test(row))blocks.push('<blockquote>'+safeInline(row.replace(/^>\s?/,''))+'</blockquote>')
  else blocks.push('<p>'+safeInline(row)+'</p>')
 }
 flush()
 if(inCode)blocks.push('<pre><code>'+escapeHtml(code.join('\n'))+'</code></pre>')
 return '<main class="edusphere-markdown">'+blocks.join('\n')+'</main>'
}
export const MARKDOWN_PREVIEW_CSS = '.edusphere-markdown{max-width:850px;margin:auto;padding:25px;font:16px/1.65 system-ui,sans-serif;color:#182b42}pre{overflow:auto;background:#111827;color:#e5e7eb;padding:15px;border-radius:8px}code{font-family:ui-monospace,monospace}p code,li code{background:#edf2fb;padding:2px 4px}blockquote{border-left:3px solid #297c86;margin:0;padding-left:15px}';
export function formatJsonSource(source){
 if(typeof source!=='string'||source.length>40000)throw new Error('JSON source is too large.')
 const parsed=JSON.parse(source)
 const formatted=JSON.stringify(parsed,null,2)+'\n'
 if(formatted.length>40000)throw new Error('Formatted JSON would exceed 40,000 characters.')
 return formatted
}
