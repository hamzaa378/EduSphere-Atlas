/**
 * Standalone web practice preview: never include login credentials, stored
 * grading secrets or actual API responses in the preview document.
 * The iframe MUST use sandbox="allow-scripts" without allow-same-origin.
 */
const LIMIT=40000
const SCRIPT_END='<'+'/script>'
const STYLE_END='<'+'/style>'
function escapeClosing(text,tag){return String(text).replace(new RegExp('</'+tag,'gi'),'<\\/'+tag)}
export const WEB_STUDIO_CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; frame-src 'none'; base-uri 'none'"
function validated({html,css,js}){
  const strings=[html,css,js]
  if(strings.some(x=>typeof x!=='string'||x.length>LIMIT))throw new Error('Each editor must contain at most 40,000 characters.')
}
export function buildPreviewSource(code, token){
  validated(code)
  if(typeof token!=='string'||!/^[-a-zA-Z0-9]{8,80}$/.test(token))throw new Error('Invalid preview token')
  const safeToken=JSON.stringify(token)
  const bootstrap=`<script>(function(){const token=${safeToken};\n`+
  `function send(kind,v){try{parent.postMessage({edusphereWebStudio:token,kind,message:Array.from(v).map(x=>{try{return typeof x==='string'?x:JSON.stringify(x)}catch{return '[object]'}}).join(' ')},'*')}catch{}}\n`+
  `['log','warn','error'].forEach(k=>{const old=console[k].bind(console);console[k]=function(...v){send(k,v);old(...v)}});\n`+
  `window.addEventListener('error',e=>send('error',[e.message]));\n`+
  `window.addEventListener('unhandledrejection',e=>send('error',[String(e.reason)]));\n`+
  `})();`+SCRIPT_END
  return '<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+WEB_STUDIO_CSP+'">'+
    '<meta name="viewport" content="width=device-width,initial-scale=1"><style>'+escapeClosing(code.css,'style')+STYLE_END+
    bootstrap+'</head><body>'+code.html+'<script>'+escapeClosing(code.js,'script')+SCRIPT_END+'</body></html>'
}
export function buildExportHtml(code){
  validated(code)
  return '<!doctype html><html><head><meta charset="utf-8"><style>'+escapeClosing(code.css,'style')+STYLE_END+
    '</head><body>'+code.html+'<script>'+escapeClosing(code.js,'script')+SCRIPT_END+'</body></html>'
}
