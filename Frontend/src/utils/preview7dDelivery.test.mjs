import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {moduleState,exploreModules} from './learningExplorer.js'
const src=(name)=>readFileSync(new URL(name,import.meta.url),'utf8')
test('a partial module with all returned lessons completed is not complete',()=>{const m={lessons_truncated:true,lessons:[{completed:true}]};assert.equal(moduleState(m),'in-progress');assert.deepEqual(exploreModules([m],{filter:'completed'}),[])})
test('complete module still counts normally',()=>assert.equal(moduleState({lessons:[{completed:true}]}),'completed'))
test('locked incomplete module remains locked',()=>assert.equal(moduleState({locked:true,lessons_truncated:true,lessons:[{completed:true}]}),'locked'))
test('server search applies results without re-filtering unseen replies',()=>{const s=src('../components/workspace/WorkspaceCommunityTab.vue');assert.match(s,/serverResults\.value\?\?filterTopics/);assert.match(s,/searchCourse\(true\)/);assert.match(s,/generation===searchGeneration/);assert.match(s,/searchController\?\.abort\(\)/)})
test('course search binds encoded filters and cancellation',()=>{const s=src('../services/api.js');assert.match(s,/new URLSearchParams\(\{q:filters\.query/);assert.match(s,/topic-search\/\?\$\{q\}`[, ]*\{signal\}/)})
test('partial path cannot be exported as a complete blueprint or display complete message',()=>{const s=src('../components/workspace/WorkspaceLearningPathTab.vue');assert.match(s,/Incomplete learning path cannot be exported/);assert.match(s,/!data\.modules_truncated&&!data\.lessons_truncated&&data\.total_lessons/);assert.match(s,/generation===loadGeneration/);assert.match(s,/onBeforeUnmount\(\(\)=>\{disposed=true/ )})
test('progressive learning path fails closed for goal and authoring controls',()=>{const s=src('../components/workspace/WorkspaceLearningPathTab.vue');assert.match(s,/v-else-if="pathReady"/);assert.match(s,/!goalReady\|\|savingGoal/);assert.match(s,/if\(!goalReady\.value\|\|savingGoal\.value/);assert.match(s,/pathReady\.value=true;loading\.value=false/)})
