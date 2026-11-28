import test from 'node:test'
import assert from 'node:assert/strict'
import {WEB_STUDIO_CSP,buildExportHtml,buildPreviewSource} from './src/utils/webStudio.js'
test('preview has opaque-origin-ready CSP before user content',()=>{
 const doc=buildPreviewSource({html:'<h1>Test</h1>',css:'body{color:red}',js:'console.log("hi")'},'a-token-123456')
 assert.ok(doc.indexOf('Content-Security-Policy')<doc.indexOf('<h1>Test'))
 assert.match(WEB_STUDIO_CSP,/connect-src 'none'/)
 assert.match(doc,/body\{color:red\}<\/style>/)
 assert.match(doc,/console\.log\("hi"\)<\/script>/)
 assert.ok(!doc.includes('ODBC_PASSWORD'))
})
test('closing tags inside source do not escape source blocks',()=>{
 const doc=buildPreviewSource({html:'x',css:'/* </style> */',js:'console.log("</script>")'},'token-12345678')
 assert.ok(doc.includes('<\\/script>'))
 assert.ok(doc.includes('<\\/style>'))
})
test('source bounds and tokens are validated',()=>{
 assert.throws(()=>buildPreviewSource({html:'a'.repeat(40001),css:'',js:''},'token-12345678'))
 assert.throws(()=>buildPreviewSource({html:'',css:'',js:''},'<script>'))
 assert.ok(buildExportHtml({html:'Hi',css:'',js:'console.log(1)'}).includes('console.log(1)</script>'))
})
const source=await import('node:fs/promises').then(fs=>fs.readFile(new URL('./src/views/WebStudioView.vue',import.meta.url),'utf8'))
test('sandbox does not grant same-origin or top-level navigation',()=>{
 assert.match(source,/sandbox="allow-scripts"/)
 assert.doesNotMatch(source,/allow-same-origin/)
 assert.match(source,/event.source!==frame.value\?\.contentWindow/)
})
