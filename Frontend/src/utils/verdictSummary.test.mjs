import test from 'node:test'
import assert from 'node:assert/strict'
import {verdictSummary} from './verdictSummary.js'
const suffix='[verdict-v1: pass=1, wrong_output=2, runtime_error=0, time_limit=1, output_limit=0, compile_error=0]'
test('versioned verdicts separate instructor note and counts',()=>{const r=verdictSummary('Manual review. '+suffix);assert.equal(r.note,'Manual review.');assert.equal(r.counts.wrong_output,2);assert.match(r.description,/Time limit: 1/)})
test('legacy or invalid evidence is not reconstructed',()=>{for(const value of [null,'Passed 1/2 test cases.',suffix.replace('pass=1','pass=20'),suffix.replace('compile_error=0','compile_error=1')])assert.equal(verdictSummary(value).counts,null)})
