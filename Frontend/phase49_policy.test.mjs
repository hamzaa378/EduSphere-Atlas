import test from 'node:test'
import assert from 'node:assert/strict'
import {policyDraft,policyPayload} from './src/utils/phase49Policy.js'
const base=()=>policyDraft({defaults:{credit_limit:'21',prevent_clash:true},program_credit_limits:{'3':'18'},courses:{'2':{prerequisites:{'1':'6.5'},corequisites:[4]}}})
test('null deployment defaults round trip',()=>assert.equal(policyPayload(policyDraft(null)),null))
test('preserves saved credit, program and course configuration',()=>assert.deepEqual(policyPayload(base()),{defaults:{credit_limit:'21',prevent_duplicate:false,prevent_clash:true},program_credit_limits:{3:'18'},courses:{2:{prerequisites:{1:'6.5'},corequisites:[4]}}}))
test('duplicate course IDs rejected',()=>{let d=base();d.courses.push(d.courses[0]);assert.throws(()=>policyPayload(d),/Duplicate/)})
test('duplicate program IDs rejected',()=>{let d=base();d.programs.push(d.programs[0]);assert.throws(()=>policyPayload(d),/Duplicate/)})
test('self requirement rejected',()=>{let d=base();d.courses[0].corequisites.push({course:'2'});assert.throws(()=>policyPayload(d),/itself/)})
test('duplicate prerequisite rejected',()=>{let d=base();d.courses[0].prerequisites.push({course:'1',grade:'5'});assert.throws(()=>policyPayload(d),/Duplicate/)})
test('invalid credits rejected',()=>{let d=base();d.credit='201';assert.throws(()=>policyPayload(d))})
test('invalid grade precision rejected',()=>{let d=base();d.courses[0].prerequisites[0].grade='6.123';assert.throws(()=>policyPayload(d))})
test('invalid identifiers rejected',()=>{let d=base();d.courses[0].course='01';assert.throws(()=>policyPayload(d))})
test('policy bytes capped',()=>{let d=base();d.courses=Array.from({length:200},(_,i)=>({course:String(i+1),prerequisites:[],corequisites:[]}));assert.throws(()=>policyPayload(d),/4000/)})
