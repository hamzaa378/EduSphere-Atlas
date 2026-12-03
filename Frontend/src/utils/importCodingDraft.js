import {normalizeCaseBatch} from './codingCaseBatch.js'
import {validateStructuredDraft} from './structuredDraft.js'
const languages=new Set(['python','c','cpp','java','javascript','typescript','go','ruby','php','perl'])
export function validateImportedCodingDraft(text){
 if(typeof text!=='string'||new TextEncoder().encode(text).length>128000)throw new Error('Test configuration exceeds 128 KB.')
 let value
 try{value=JSON.parse(text)}catch{throw new Error('Invalid coding configuration JSON.')}
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(k=>!['languages','tests','assessment_mode','function_signature'].includes(k)))throw new Error('Unsupported coding configuration fields.')
 if(!Array.isArray(value.languages)||!value.languages.length||new Set(value.languages).size!==value.languages.length||value.languages.some(l=>!languages.has(l)))throw new Error('Select distinct supported programming languages.')
 if(value.assessment_mode!==undefined&&value.assessment_mode!=='console')return validateStructuredDraft(value)
 if('function_signature' in value)throw new Error('Function signature requires a function assessment.')
 return {...value,tests:normalizeCaseBatch(value.tests)}
}
