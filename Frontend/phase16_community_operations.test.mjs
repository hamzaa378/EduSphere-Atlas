import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { filterTopics, filterStudy, filterTeams } from './src/utils/communityFilters.js'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
const posts=[
 {post_id:4,title:'Linear algebra',body:'Matrices',post_kind:'QNA',post_status:'RESOLVED',author_name:'Student'},
 {post_id:10,title:'Assignment',body:'Due date',post_kind:'DISCUSSION',post_status:'OPEN',author_name:'Instructor'},
 {post_id:3,parent_post_id:4,title:'',body:'reply',post_kind:'QNA',post_status:'OPEN'}
]
test('community topics are filtered by permission-scoped API rows and replies are excluded',()=>{
 assert.deepEqual(filterTopics(posts).map(p=>p.post_id),[10,4])
 assert.deepEqual(filterTopics(posts,{kind:'QNA',status:'RESOLVED'}).map(p=>p.post_id),[4])
 assert.deepEqual(filterTopics(posts,{query:'matrices'}).map(p=>p.post_id),[4])
 assert.deepEqual(filterTopics(posts,{order:'oldest'}).map(p=>p.post_id),[4,10])
})
test('private notes and bookmarks support type and search',()=>{
 const rows=[{title:'Lecture 2',body:'Matrix operations',item_kind:'NOTE'},{title:'Slides',body:'',item_kind:'BOOKMARK'}]
 assert.equal(filterStudy(rows,'matrix').length,1)
 assert.equal(filterStudy(rows,'','BOOKMARK').length,1)
 assert.equal(filterStudy(rows,'','NOTE').length,1)
})
test('group list can filter active and archived teams',()=>{
 const teams=[{team_name:'Blue',team_status:'OPEN'},{team_name:'Red',team_status:'ARCHIVED'}]
 assert.equal(filterTeams(teams,'blue','OPEN').length,1)
 assert.equal(filterTeams(teams,'','ARCHIVED').length,1)
 assert.equal(filterTeams(teams,'green').length,0)
})
test('new note edit is explicitly server-backed, not only visual',()=>{
 const vue=read('./src/components/workspace/WorkspaceCommunityTab.vue')
 const api=read('./src/services/api.js')
 assert.match(vue,/editingStudyId/)
 assert.match(vue,/api\.collaboration\.updateItem/)
 assert.match(api,/updateItem:/)
 assert.match(vue,/visibleRoots/)
 assert.match(vue,/Show 20 more conversations/)
})
test('operations dashboard is lazy, admin-only and read-only',()=>{
 const routes=read('./src/router/index.js')
 const api=read('./src/services/api.js')
 const view=read('./src/views/admin/AdminOperationsView.vue')
 assert.match(routes,/admin\/operations.*roles: \['ADMIN'\]/)
 assert.match(api,/\/admin\/manage\/operations\//)
 assert.match(view,/api\.adminManagement\.operations/)
 assert.match(view,/not a database backup/i)
})
