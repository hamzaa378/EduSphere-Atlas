import {test} from 'node:test'
import assert from 'node:assert/strict'
import {compilerSourceZip} from './src/utils/compilerExport.js'
const bytes=new TextDecoder()
function contains(zip,text){return bytes.decode(zip).includes(text)}
test('all ten compiler sources export to standard ZIP with correct entry name',()=>{
 const files={python:'main.py',c:'main.c',cpp:'main.cpp',javascript:'main.js',typescript:'main.ts',
 java:'Main.java',go:'main.go',ruby:'main.rb',php:'main.php',perl:'main.pl'}
 for(const [language,filename] of Object.entries(files)){
  const zip=compilerSourceZip(language,'source file content')
  const view=new DataView(zip.buffer)
  assert.equal(view.getUint32(0,true),0x04034b50,language)
  assert.ok(contains(zip,filename),language)
  assert.ok(contains(zip,'source file content'),language)
  assert.ok(contains(zip,'README.md'),language)
 }
})
test('multi-file ZIP includes actual helper source and rejects traversal and unexpected extensions',()=>{
 const zip=compilerSourceZip('python','from helper import square\nprint(square(2))',JSON.stringify({'helper.py':'def square(x):return x*x'}))
 assert.ok(contains(zip,'helper.py'))
 assert.ok(contains(zip,'def square(x):return x*x'))
 assert.throws(()=>compilerSourceZip('python','x',JSON.stringify({'../x.py':'bad'})))
 assert.throws(()=>compilerSourceZip('cpp','int main(){}',JSON.stringify({'helper.js':'bad'})))
 assert.throws(()=>compilerSourceZip('unknown','main'))
})
