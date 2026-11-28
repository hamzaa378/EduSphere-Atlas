import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
const component=readFileSync('src/components/university/ProgressPreview.vue','utf8'),services=readFileSync('src/components/university/StudentServices.vue','utf8');
test('explicit policy inputs and disclaimer',()=>{assert.match(component,/point=ref\(''\),credits=ref\(''\)/);assert.match(component,/not a graduation decision/);assert.match(component,/REVIEW_REQUIRED/)});
test('invalidation and auth guard',()=>{assert.match(component,/watch\(\[repeat,point,credits,required/);assert.match(component,/epoch===getAuthEpoch\(\)/);assert.match(component,/onBeforeUnmount\(invalidate\)/)});
test('record scope mounts preview only when authorized record loaded',()=>{assert.match(services,/<ProgressPreview v-if="record"/);assert.match(services,/:student-id="admin\?record.student.student_id:null"/)});
