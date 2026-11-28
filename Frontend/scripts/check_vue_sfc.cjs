// Run after npm ci to validate all Vue SFC scripts and templates.
const fs=require('node:fs'),path=require('node:path')
const {parse,compileScript,compileTemplate}=require('@vue/compiler-sfc')
const base=path.resolve(__dirname,'..','src');let total=0,failed=0
function walk(dir){for(const file of fs.readdirSync(dir,{withFileTypes:true})){
 const name=path.join(dir,file.name)
 if(file.isDirectory())walk(name)
 else if(file.name.endsWith('.vue')){
  total++
  const code=fs.readFileSync(name,'utf8')
  try{
   const result=parse(code,{filename:name})
   if(result.errors.length)throw new Error(result.errors.map(String).join('; '))
   const {descriptor}=result
   if(descriptor.script||descriptor.scriptSetup)compileScript(descriptor,{id:`p24_${total}`})
   if(descriptor.template){const compiled=compileTemplate({source:descriptor.template.content,filename:name,id:`p24_${total}`,compilerOptions:{mode:'module'}})
    if(compiled.errors.length)throw new Error(compiled.errors.map(String).join('; '))}
  }catch(e){failed++;console.error('FAIL:',path.relative(base,name),e.message)}
 }
}}
walk(base)
console.log(`Vue SFC check: ${total-failed}/${total} passed`)
if(failed)process.exitCode=1
