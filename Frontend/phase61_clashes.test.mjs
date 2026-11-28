import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
const c=readFileSync('src/components/university/StudentClashPreview.vue','utf8'),p=readFileSync('src/views/admin/AdminSemesterPlannerView.vue','utf8');
test('preview is opt-in and scope bound',()=>{assert.match(c,/api.adminManagement.studentClashPreview\(props.semester,proposal\)/);assert.match(c,/proposed&&!props.validProposal/);assert.match(p,/:semester="selected"/)});
test('stale inputs and account invalidation',()=>{assert.match(c,/epoch===getAuthEpoch\(\)/);assert.match(c,/props.semester,props.candidate,props.day,props.start,props.end/);assert.match(c,/onBeforeUnmount\(clear\)/)});
test('unresolved slot warnings and aggregate projection',()=>{assert.match(c,/unknown_slot_offerings/);assert.match(c,/incomplete slots remain unresolved/);assert.match(c,/distinct_affected_students/);assert.doesNotMatch(c,/student_id/)});
