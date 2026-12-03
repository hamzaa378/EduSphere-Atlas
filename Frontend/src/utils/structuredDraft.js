// Advisory client validation; the server remains authoritative. No code execution.
import { normalizeCaseBatch } from './codingCaseBatch.js'
const ident = s => typeof s==='string' && /^[A-Za-z_][A-Za-z0-9_]{0,39}$/.test(s) && !s.toLowerCase().startsWith('sqlite_')
const keywords=new Set('False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield'.split(' '))
const rubyKeywords=new Set('alias and begin break case class def defined do else elsif end ensure false for if in module next nil not or redo rescue retry return self super then true undef unless until when while yield __FILE__ __LINE__ __ENCODING__ BEGIN END'.split(' '))
const rubyName=v=>/^[a-z_][A-Za-z0-9_]{0,39}$/.test(v)&&!rubyKeywords.has(v)
const size=s=>new TextEncoder().encode(s).length
function fail(message){throw new Error(message)}
function jsonValue(v,depth=0){
 if(depth>12)fail('JSON nesting exceeds limit.')
 if(v===null||typeof v==='boolean')return
 if(typeof v==='string'){if([...v].some(c=>c.length===1&&/[\uD800-\uDFFF]/.test(c)))fail('Invalid Unicode.');return}
 if(typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=Number.MAX_SAFE_INTEGER)return
 if(Array.isArray(v)&&v.length<=256){v.forEach(x=>jsonValue(x,depth+1));return}
 if(v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length<=64){Object.values(v).forEach(x=>jsonValue(x,depth+1));return}
 fail('Unsupported or oversized JSON value.')
}
export function validateSignature(name,parameters){
 if(!ident(name)||keywords.has(name)||!Array.isArray(parameters)||parameters.length>8||new Set(parameters).size!==parameters.length||parameters.some(p=>!ident(p)||keywords.has(p)))fail('Use a valid Python function name and up to eight unique positional parameter names.')
 return {name,parameters:[...parameters]}
}
export function validateFixture(value){
 if(!value||Object.keys(value).join(',')!=='tables'||!Array.isArray(value.tables)||value.tables.length<1||value.tables.length>4)fail('Provide one to four tables.')
 const seen=new Set()
 for(const t of value.tables){
  if(!t||Object.keys(t).sort().join(',')!=='columns,name,rows'||!ident(t.name)||seen.has(t.name.toLowerCase()))fail('Invalid or duplicate table name.')
  seen.add(t.name.toLowerCase())
  if(!Array.isArray(t.columns)||t.columns.length<1||t.columns.length>12||t.columns.some(c=>!ident(c))||new Set(t.columns.map(c=>c.toLowerCase())).size!==t.columns.length)fail('Use 1–12 unique valid column names.')
  if(!Array.isArray(t.rows)||t.rows.length>100||t.rows.some(r=>!Array.isArray(r)||r.length!==t.columns.length||r.some(v=>v!==null&&typeof v!=='string'&&typeof v!=='number')))fail('Use up to 100 rows with text, numeric or null cells matching the column count.')
 }
 jsonValue(value);if(size(JSON.stringify(value))>4096)fail('Fixture exceeds 4096 UTF-8 bytes.')
 return value
}
export function structuredCase(mode,signature,test){
 const input=JSON.parse(test.input), expected=JSON.parse(test.expected_output)
 jsonValue(input);jsonValue(expected)
 if(mode==='python_function'||mode==='ruby_function'){const sig=validateSignature(signature?.name,signature?.parameters);if(mode==='ruby_function'&&![sig.name,...sig.parameters].every(rubyName))fail('Invalid Ruby method or parameter name.');if(!Array.isArray(input)||input.length!==sig.parameters.length)fail('Input must be a JSON argument array matching the signature.')}
 else if(mode==='sqlite_select'){validateFixture(input);if(!Array.isArray(expected)||expected.length>100||expected.some(r=>!Array.isArray(r)||r.length<1||r.length>64||r.some(x=>x!==null&&!['string','number'].includes(typeof x)))||new Set(expected.map(r=>r.length)).size>1)fail('Expected SQL result must be an array of up to 100 rows.')}
 else fail('Unknown structured mode.')
 if((test.comparison&&test.comparison!=='exact')||test.accepted_outputs?.length||'absolute_tolerance' in test||'relative_tolerance' in test)fail('Structured cases require exact JSON results, without alternatives or tolerances.')
 if(size(JSON.stringify(input))>4096||size(JSON.stringify(expected))>8192)fail('Case exceeds JSON byte limit.')
 return test
}
export function validateStructuredDraft(config){
 if(!config||!['python_function','ruby_function','sqlite_select'].includes(config.assessment_mode)||JSON.stringify(config.languages)!==JSON.stringify([config.assessment_mode==='ruby_function'?'ruby':'python']))fail('Structured assessments require the designated carrier language.')
 if(config.assessment_mode==='sqlite_select'&&'function_signature' in config)fail('SQL does not use a function signature.')
 const tests=normalizeCaseBatch(config.tests)
 for(const t of tests)structuredCase(config.assessment_mode,config.function_signature,t)
 return {...config,tests}
}
export function starterFor(mode,signature){
 if(mode==='sqlite_select')return 'SELECT /* columns */\nFROM /* table */;'
 const sig=validateSignature(signature?.name,signature?.parameters)
 if(mode==='ruby_function'){if(![sig.name,...sig.parameters].every(rubyName))fail('Invalid Ruby method or parameter name.');return `def ${sig.name}(${sig.parameters.join(', ')})\n  # Return your result\n  nil\nend\n`}
 return `def ${sig.name}(${sig.parameters.join(', ')}):\n    # Return your result\n    pass\n`
}
export function fixtureCell(text){const value=JSON.parse(text);if(value!==null&&typeof value!=='number'&&typeof value!=='string')fail('Cell must be a JSON string, number or null.');jsonValue(value);return value}
