import test from 'node:test'
import assert from 'node:assert/strict'
import { cleanPreset, savePreset, loadPresets, deletePreset } from './src/utils/assessmentPresets.js'
const memory = new Map()
globalThis.localStorage = {
  getItem: key => memory.get(key) ?? null,
  setItem: (key,value) => memory.set(key,String(value)),
  removeItem: key => memory.delete(key),
}
test('quiz preset strips official, time, author and answer keys',()=>{
 const output=cleanPreset('quiz',{mode:'GRADED',component_id:91,offering_id:82,open_at:'2026-11-10',quiz_title:'Practice',duration_minutes:30,max_attempts:3,randomize_questions:'Y',question_draw_count:10,answers:['secret']})
 assert.equal(output.mode,'PRACTICE')
 for(const prop of ['component_id','offering_id','open_at','answers']) assert.equal(prop in output,false)
 assert.equal(output.question_draw_count,10)
})
test('assignment preset strips hidden coding tests and assessment component',()=>{
 const output=cleanPreset('assignment',{mode:'GRADED',component_id:42,due_date:'2026-11-10',submission_mode:'CODE_ONLY',assignment_title:'Lab',assignment_description:'Solve the task',coding_config:{tests:[{input:'private'}]}})
 assert.equal(output.mode,'PRACTICE')
 for(const prop of ['component_id','due_date','coding_config'])assert.equal(prop in output,false)
})
test('presets are owner- and kind-scoped, bounded, and deletable',()=>{
 assert.equal(savePreset('teacher_one','quiz','Week 1',{quiz_title:'A'}).ok,true)
 assert.equal(loadPresets('teacher_one','quiz').length,1)
 assert.equal(loadPresets('teacher_two','quiz').length,0)
 assert.equal(loadPresets('teacher_one','assignment').length,0)
 assert.equal(deletePreset('teacher_one','quiz','Week 1'),true)
 assert.equal(loadPresets('teacher_one','quiz').length,0)
})
