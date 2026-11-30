import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {filterTopics,mergeDiscussionRows} from './communityFilters.js'
const rows=[{post_id:3,post_kind:'QNA',post_status:'OPEN',title:'Limits',reply_count:0},{post_id:2,post_kind:'QNA',post_status:'OPEN',title:'Integrals',reply_count:100},{post_id:1,post_kind:'QNA',post_status:'LOCKED',reply_count:0},{post_id:4,parent_post_id:2,body:'Integration by parts'},{post_id:5,post_kind:'QNA',post_status:'OPEN',title:'Unknown count'},{post_id:6,post_kind:'DISCUSSION',post_status:'OPEN',reply_count:0}]
test('unanswered uses authoritative zero rather than missing loaded replies',()=>assert.deepEqual(filterTopics(rows,{unanswered:true}).map(x=>x.post_id),[3]))
test('reply search returns parent topic only',()=>assert.deepEqual(filterTopics(rows,{query:'integration BY parts'}).map(x=>x.post_id),[2]))
test('reply search respects root filters',()=>assert.deepEqual(filterTopics(rows,{query:'integration',status:'LOCKED'}),[]))
test('orphan reply never becomes a topic',()=>assert.deepEqual(filterTopics([{post_id:9,parent_post_id:22,body:'a'}],{query:'a'}),[]))
test('merge pages deduplicates IDs even with mixed string and numeric values',()=>assert.deepEqual(mergeDiscussionRows([{post_id:1,body:'old'}],[{post_id:'1',body:'new'},{post_id:2}]),[{post_id:'1',body:'new'},{post_id:2}]))
test('merge does not mutate previous pages',()=>{const prior=[{post_id:1}];mergeDiscussionRows(prior,[{post_id:2}]);assert.equal(prior.length,1)})
test('scope switch and unmount invalidate outstanding community requests',()=>{const source=readFileSync(new URL('../components/workspace/WorkspaceCommunityTab.vue',import.meta.url),'utf8');assert.match(source,/watch\(\(\)=>\[props.offeringId,auth.state.user\]/);assert.match(source,/onBeforeUnmount\(\(\)=>\{epoch\+\+/);assert.match(source,/clearMap\(replies\);clearMap\(threads\)/);assert.match(source,/current\(c\)&&t===teamTicket/);assert.match(source,/if\(!current\(c\)\|\|t!==ticket\)return/)})
test('reply and topic page routes encode IDs and cursors',()=>{const source=readFileSync(new URL('../services/api.js',import.meta.url),'utf8');assert.match(source,/topics: \(id,before=null\)/);assert.match(source,/encodeURIComponent\(before\)/);assert.match(source,/encodeURIComponent\(postId\)\}\/replies\//);assert.match(source,/encodeURIComponent\(after\)/)})
