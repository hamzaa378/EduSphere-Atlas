import fs from 'node:fs'
import path from 'node:path'
import assert from 'node:assert/strict'
import {parse,compileScript,compileTemplate} from '@vue/compiler-sfc'
const dir=path.resolve('src');const problems=[];let count=0
function walk(folder){for(const entry of fs.readdirSync(folder,{withFileTypes:true})){const full=path.join(folder,entry.name);if(entry.isDirectory())walk(full);else if(entry.name.endsWith('.vue')){const source=fs.readFileSync(full,'utf8');const {descriptor,errors}=parse(source,{filename:full});for(const e of errors)problems.push([full,String(e)]);if(!errors.length){try{if(descriptor.scriptSetup||descriptor.script)compileScript(descriptor,{id:'edusphere-'+count})}catch(e){problems.push([full,'SCRIPT '+e.message])}if(descriptor.template){const result=compileTemplate({source:descriptor.template.content,filename:full,id:'edusphere-'+count});for(const e of result.errors||[])problems.push([full,'TEMPLATE '+String(e)])}}count++}}}
walk(dir)
for(const [name,error] of problems)console.error(path.relative(dir,name),error)
assert.equal(problems.length,0,`${problems.length} Vue compilation errors`)
console.log(`PASS: ${count} Vue SFCs parsed and compiled`)
