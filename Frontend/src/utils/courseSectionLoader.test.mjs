import test from 'node:test'
import assert from 'node:assert/strict'
import {createCourseSectionLoader,plannedCourseSections,requiredCourseSections} from './courseSectionLoader.js'
const deferred=()=>{let resolve,reject;const promise=new Promise((r,j)=>{resolve=r;reject=j});return {promise,resolve,reject}}
function fixture(fetchers){
  const controller=new AbortController(),states=[],values=[];let current=true
  const loader=createCourseSectionLoader({fetchers,signal:controller.signal,current:()=>current,onState:(...a)=>states.push(a),onValue:(...a)=>values.push(a)})
  return {controller,states,values,loader,invalidate:()=>{current=false}}
}
test('overview needs only three hero lists; staff and student other data deferred',()=>{
  for(const role of ['STUDENT','INSTRUCTOR','ADMIN'])assert.deepEqual(plannedCourseSections('overview',role),['Assignments','Quizzes','Materials'])
  assert.deepEqual(plannedCourseSections('announcements','STUDENT'),['Announcements','Assignments','Quizzes','Materials'])
})
test('tab prerequisites retain roster, attendance and sessions only in permitted role plans',()=>{
  assert.deepEqual(requiredCourseSections('assignments','INSTRUCTOR'),['Assignments','Roster'])
  assert.deepEqual(requiredCourseSections('community','STUDENT'),['Assignments'])
  assert.deepEqual(requiredCourseSections('record-attendance','ADMIN'),['Sessions','Roster'])
  assert.deepEqual(requiredCourseSections('attendance','INSTRUCTOR'),[])
  assert.deepEqual(requiredCourseSections('attendance','STUDENT'),['Attendance'])
  assert.deepEqual(requiredCourseSections('record-attendance','STUDENT'),[])
  assert.deepEqual(requiredCourseSections('exams','STUDENT'),['Exams'])
})
test('same-section in-flight and completed reads are reused across tab switches',async()=>{
  const d=deferred();let count=0
  const f=fixture({Materials:()=>{count++;return d.promise}})
  const a=f.loader.ensure('Materials'),b=f.loader.ensure('Materials');assert.equal(a,b)
  d.resolve([1]);await a;await f.loader.ensure('Materials');await f.loader.ensure('Materials',true)
  assert.equal(count,1);assert.deepEqual(f.values,[['Materials',[1]]])
})
test('fast section becomes ready without waiting for slow section',async()=>{
  const d=deferred();const f=fixture({Assignments:()=>d.promise,Materials:()=>[1]})
  const slow=f.loader.ensure('Assignments');await f.loader.ensure('Materials')
  assert.deepEqual(f.values,[['Materials',[1]]]);d.resolve([]);await slow
  assert.deepEqual(f.values,[['Materials',[1]],['Assignments',[]]])
})
test('failed read is isolated and retry repeats only failed section',async()=>{
  let calls=0;const f=fixture({Materials:()=>{if(++calls===1)throw Error('offline');return []},Quizzes:()=>[2]})
  await Promise.all([f.loader.ensure('Materials'),f.loader.ensure('Quizzes')]);assert.equal(f.states.find(x=>x[1]==='error')[0],'Materials')
  await f.loader.ensure('Materials');assert.equal(calls,1);await f.loader.ensure('Materials',true);assert.equal(calls,2)
  assert.deepEqual(f.values,[['Quizzes',[2]],['Materials',[]]])
})
test('abort and invalidated account suppress old results and failure callbacks',async()=>{
  for(const mode of ['abort','epoch']){
    const d=deferred(),f=fixture({Roster:()=>d.promise});const job=f.loader.ensure('Roster');await Promise.resolve()
    if(mode==='abort')f.controller.abort();else f.invalidate()
    d.resolve({students:[{id:1}]});await job;assert.deepEqual(f.values,[]);assert.equal(f.states.length,1)
    await f.loader.ensure('Roster',true);assert.equal(f.states.length,1)
  }
})
test('reset before dispatch avoids sending any obsolete request',async()=>{
  let calls=0;const f=fixture({Exams:()=>++calls});const p=f.loader.ensure('Exams');f.controller.abort();await p;assert.equal(calls,0)
})
test('unavailable fetcher never dispatches and a new scope cannot reuse private data',async()=>{
  const first=fixture({Roster:()=>[1]});await first.loader.ensure('Roster')
  const second=fixture({Materials:()=>[2]});await second.loader.ensure('Roster');assert.deepEqual(second.values,[])
  await second.loader.ensure('Materials');assert.deepEqual(second.values,[['Materials',[2]]])
})
