<script setup>
import { courseResourceLink } from '../../utils/lmsNavigation.js'
import PracticeAssignmentReviews from './PracticeAssignmentReviews.vue'
import SavedDiscussions from './SavedDiscussions.vue'
import OfficialGroups from './OfficialGroups.vue'
import AssignedPeerReviews from './AssignedPeerReviews.vue'
import { computed, onMounted, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { auth } from '../../stores/auth.js'
import { getAuthEpoch } from '../../services/http.js'
import { filterTopics, filterStudy, filterTeams, mergeDiscussionRows } from '../../utils/communityFilters.js'

const props=defineProps({offeringId:{type:Number,required:true},assignments:{type:Array,default:()=>[]},roster:{type:Array,default:()=>[]}})
const instructor=computed(()=>auth.state.user?.role==='INSTRUCTOR')
const student=computed(()=>auth.state.user?.role==='STUDENT')
const mode=ref('discussions')
const topics=ref([]), items=ref([]), teams=ref([]),selectedTeam=ref(null)
const loading=ref(false),pending=ref(false),error=ref(''),draft=reactive({title:'',body:'',kind:'DISCUSSION'})
const study=reactive({item_kind:'NOTE',title:'',body:'',resource_path:''})
const teamCreate=reactive({team_name:'',assignment_id:''})
const newMember=ref(''),revisionText=ref(''),reviewText=ref('')
const feedbackFor=ref(null),reviewMarks=ref('')
const nextTopic=ref(null), pagingTopics=ref(false), unanswered=ref(false)
const threads=reactive({}), threadBusy=reactive({})
const contextKey=ref(0)
const topicSearch=ref(''), topicKind=ref('ALL'), topicStatus=ref('ALL'), topicOrder=ref('newest'), topicLimit=ref(20)
const studySearch=ref(''), studyKind=ref('ALL'), editingStudyId=ref(null)
const teamSearch=ref(''), teamStatus=ref('ALL')
const serverResults=ref(null),serverCursor=ref(null),serverBusy=ref(false),serverError=ref('')
let searchGeneration=0,searchController=null
function clearServerSearch(){searchGeneration++;searchController?.abort();searchController=null;serverResults.value=null;serverCursor.value=null;serverBusy.value=false;serverError.value=''}
async function searchCourse(more=false){
 if(loading.value||pending.value||serverBusy.value||(more&&serverCursor.value==null))return
 const cursor=more?serverCursor.value:null
 const c=context(), t=ticket, generation=++searchGeneration
 searchController?.abort();const controller=new AbortController();searchController=controller
 const filters={query:topicSearch.value,kind:topicKind.value,status:topicStatus.value,order:topicOrder.value,unanswered:unanswered.value}
 serverBusy.value=true;serverError.value=''
 const valid=()=>current(c)&&t===ticket&&generation===searchGeneration&&!controller.signal.aborted
 try{
  const result=await api.collaboration.searchTopics(c.offering,filters,cursor,controller.signal)
  if(!valid())return
  serverResults.value=result.topics;serverCursor.value=result.next_cursor??null;topicLimit.value=20
 }catch(e){if(valid())serverError.value=e.message||'Course search unavailable.'}
 finally{if(valid()){serverBusy.value=false;searchController=null}}
}
const searchRows=computed(()=>Object.values(threads).reduce((rows,thread)=>mergeDiscussionRows(rows,thread.rows),topics.value))
const filteredRoots=computed(()=>serverResults.value??filterTopics(searchRows.value, {query:topicSearch.value,kind:topicKind.value,status:topicStatus.value,order:topicOrder.value,unanswered:unanswered.value}))
const visibleRoots=computed(()=>filteredRoots.value.slice(0,topicLimit.value))
const filteredItems=computed(()=>filterStudy(items.value,studySearch.value,studyKind.value))
const filteredTeams=computed(()=>filterTeams(teams.value,teamSearch.value,teamStatus.value))
const replies=reactive({})
let ticket=0, epoch=0, teamTicket=0
const clearMap=map=>Object.keys(map).forEach(key=>delete map[key])
const context=()=>({epoch,offering:props.offeringId,user:auth.state.user,authEpoch:getAuthEpoch()})
const current=c=>c.epoch===epoch&&c.offering===props.offeringId&&c.user===auth.state.user&&c.authEpoch===getAuthEpoch()
const roots=computed(()=>topics.value.filter(p=>!p.parent_post_id))
const children=id=>threads[id]?.rows || topics.value.filter(p=>String(p.parent_post_id)===String(id)).sort((a,b)=>Number(a.post_id)-Number(b.post_id))
const practice=computed(()=>props.assignments.filter(a=>!a.component_id||a.is_practice==='Y'))
const canPost=computed(()=>student.value || instructor.value)
function stamp(x){if(!x)return '';const date=new Date(String(x).replace(' ','T'));return Number.isNaN(date.valueOf())?String(x):date.toLocaleString()}
async function refresh(){
 clearServerSearch();const c=context(), t=++ticket;loading.value=true;error.value='';pagingTopics.value=false;clearMap(threadBusy)
 try {
  const data=await api.collaboration.overview(c.offering)
  if(!current(c)||t!==ticket)return
  topics.value=data?.posts||[];items.value=data?.study_items||[];teams.value=data?.teams||[]
  nextTopic.value=data?.next_topic_before??null;clearMap(threads)
 }catch(e){if(current(c)&&t===ticket)error.value=e.message||'Unable to load community'}finally{if(current(c)&&t===ticket)loading.value=false}
}
async function olderTopics(){
 if(loading.value||pagingTopics.value||pending.value||nextTopic.value==null)return
 const c=context(), t=ticket, before=nextTopic.value;pagingTopics.value=true
 try{const data=await api.collaboration.topics(c.offering,before);if(!current(c)||t!==ticket)return
  topics.value=mergeDiscussionRows(topics.value,data.topics);nextTopic.value=data.next_before??null
 }catch(e){if(current(c)&&t===ticket)error.value=e.message||'Unable to load older topics'}finally{if(current(c)&&t===ticket)pagingTopics.value=false}
}
async function loadThread(id,more=false){
 if(loading.value||pending.value||threadBusy[id])return
 const c=context(),t=ticket,after=more?threads[id]?.next:null
 if(more&&after==null)return
 threadBusy[id]=true
 try{const data=await api.collaboration.thread(c.offering,id,after);if(!current(c)||t!==ticket)return
  threads[id]={rows:mergeDiscussionRows(more?threads[id].rows:[],data.replies),next:data.next_after??null}
 }catch(e){if(current(c)&&t===ticket)error.value=e.message||'Unable to load replies'}finally{if(current(c)&&t===ticket)delete threadBusy[id]}
}
async function work(fn,success){
 if(pending.value||loading.value||!auth.state.user)return false
 const c=context();pending.value=true
 try{await fn();if(!current(c))return false;toast.success(success);await refresh();return current(c)}catch(e){if(current(c))toast.error(e.message||'Request failed');return false}finally{if(current(c))pending.value=false}
}
async function createTopic(){const saved={...draft};if(await work(()=>api.collaboration.post(props.offeringId,{title:saved.title,body:saved.body,post_kind:saved.kind}), 'Topic posted')){if(draft.title===saved.title&&draft.body===saved.body&&draft.kind===saved.kind){draft.title='';draft.body=''}}}
async function reply(id,peer=false){const original=String(replies[id]||''),body=original.trim();if(!body)return;if(await work(()=>api.collaboration.post(props.offeringId,{parent_post_id:id,body,peer_feedback:peer}),'Reply posted')&&replies[id]===original)replies[id]=''}
async function acknowledgeTopic(id){await work(()=>api.collaboration.markRead(props.offeringId,id),'Discussion snapshot acknowledged')}
async function markTopic(id,status){if(status==='LOCKED'&&!confirm('Lock this discussion? New replies will be blocked.'))return;await work(()=>api.collaboration.setPostStatus(id,status),'Topic updated')}
function editStudyItem(item) {
  editingStudyId.value=item.item_id
  Object.assign(study,{item_kind:item.item_kind,title:item.title,body:item.body||'',resource_path:item.resource_path||''})
}
function cancelStudyEdit(){editingStudyId.value=null;Object.assign(study,{item_kind:'NOTE',title:'',body:'',resource_path:''})}
async function saveStudy(){
 const existing=editingStudyId.value
 const op= existing ? ()=>api.collaboration.updateItem(existing,{...study}) : ()=>api.collaboration.addItem(props.offeringId,{...study})
 if(await work(op,existing?'Study item updated':'Study item saved'))cancelStudyEdit()
}
async function removeStudy(id){if(!confirm('Delete this private study item?'))return;await work(()=>api.collaboration.deleteItem(id),'Item deleted')}
async function createTeam(){if(await work(()=>api.collaboration.createTeam(props.offeringId,teamCreate),'Practice group created'))teamCreate.team_name=''}
async function openTeam(id){if(pending.value)return;const c=context(),t=++teamTicket;selectedTeam.value=null;error.value='';newMember.value='';revisionText.value='';reviewText.value='';reviewMarks.value='';feedbackFor.value=null;try{const data=await api.collaboration.team(id);if(current(c)&&t===teamTicket)selectedTeam.value=data}catch(e){if(current(c)&&t===teamTicket)error.value=e.message}}
async function addMember(){if(!selectedTeam.value)return;const id=selectedTeam.value.team.team_id;if(await work(()=>api.collaboration.addMember(id,newMember.value),'Member added')){newMember.value='';await openTeam(id)}}
async function removeMember(studentId){if(!selectedTeam.value||!confirm('Remove this member before any contributions?'))return;const id=selectedTeam.value.team.team_id;if(await work(()=>api.collaboration.removeMember(id,studentId),'Member removed'))await openTeam(id)}
async function submitRevision(){if(!selectedTeam.value)return;const id=selectedTeam.value.team.team_id;if(!confirm('Submit a practice-only team revision? This does not submit to the official assignment.'))return;if(await work(()=>api.collaboration.submitRevision(id,revisionText.value),'Team revision saved')){revisionText.value='';await openTeam(id)}}
async function review(rid){if(!selectedTeam.value)return;const id=selectedTeam.value.team.team_id;if(await work(()=>api.collaboration.reviewRevision(id,rid,reviewText.value,reviewMarks.value),'Feedback saved')){reviewText.value='';reviewMarks.value='';feedbackFor.value=null;await openTeam(id)}}
async function archive(){if(!selectedTeam.value||!confirm('Archive this practice group?'))return;const id=selectedTeam.value.team.team_id;if(await work(()=>api.collaboration.archiveTeam(id),'Group archived'))await openTeam(id)}
function resetContext(){clearServerSearch();epoch++;ticket++;teamTicket++;contextKey.value++;topics.value=[];items.value=[];teams.value=[];selectedTeam.value=null;nextTopic.value=null;pagingTopics.value=false;loading.value=false;pending.value=false;error.value='';clearMap(replies);clearMap(threads);clearMap(threadBusy);Object.assign(draft,{title:'',body:'',kind:'DISCUSSION'});Object.assign(teamCreate,{team_name:'',assignment_id:''});newMember.value='';revisionText.value='';reviewText.value='';reviewMarks.value='';feedbackFor.value=null;cancelStudyEdit();topicLimit.value=20;topicSearch.value='';topicKind.value='ALL';topicStatus.value='ALL';topicOrder.value='newest';unanswered.value=false;studySearch.value='';studyKind.value='ALL';teamSearch.value='';teamStatus.value='ALL';mode.value='discussions'}
watch(()=>[props.offeringId,auth.state.user],()=>{resetContext();if(auth.state.user)refresh()},{flush:'sync'})
onBeforeUnmount(()=>{epoch++;ticket++;teamTicket++;clearServerSearch()})
watch([topicSearch,topicKind,topicStatus,topicOrder,unanswered],()=>{clearServerSearch();topicLimit.value=20},{flush:'sync'})
onMounted(()=>{if(auth.state.user)refresh()})
</script>
<template>
  <div class="community-v15">
    <div class="community-head">
      <div><h2>Class community</h2><p>Discuss lessons, keep personal study notes, and collaborate on practice projects.</p></div>
      <button class="btn" type="button" @click="refresh" :disabled="loading||pending">{{loading?'Loading…':'Refresh'}}</button>
    </div>
    <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
    <div class="community-tabs" role="tablist" aria-label="Community areas">
      <button v-for="tab in [['discussions','Discussions & Q&A'],['notes','My notes & bookmarks'],['groups','Practice groups'],['official','Official groups'],...(student||instructor?[['peer','Assigned reviews'],['practice-review','Practice assignment reviews'],['saved-discussions','Saved discussions']]:[])]" :key="tab[0]" type="button" role="tab" :aria-selected="mode===tab[0]" :class="{'is-active':mode===tab[0]}" @click="mode=tab[0]">{{tab[1]}}</button>
    </div>
    <AssignedPeerReviews v-if="mode==='peer'&&(student||instructor)" :offering-id="offeringId" :topics="roots" :roster="roster" />
    <PracticeAssignmentReviews v-else-if="mode==='practice-review'&&(student||instructor)" :offering-id="offeringId" :assignments="assignments"/>
    <SavedDiscussions v-else-if="mode==='saved-discussions'&&(student||instructor)" :offering-id="offeringId" :topics="roots"/>
    <section v-else-if="mode==='discussions'" class="community-stack">
      <form v-if="canPost" class="community-card" @submit.prevent="createTopic">
        <h3>Start a conversation</h3>
        <label>Type<select v-model="draft.kind" class="select"><option value="DISCUSSION">Discussion</option><option value="QNA">Question & answer</option></select></label>
        <label>Topic title<input v-model="draft.title" class="input" maxlength="160" required /></label>
        <label>Message<textarea v-model="draft.body" class="textarea" maxlength="4000" rows="3" required /></label>
        <button class="btn btn-primary" type="submit" :disabled="pending||loading">Post topic</button>
      </form>
      <div class="community-filters" aria-label="Find discussions">
        <label>Search discussions and replies<input class="input" v-model="topicSearch" type="search" maxlength="160" placeholder="Title, content or author" /></label>
        <label>Type<select class="select" v-model="topicKind"><option value="ALL">All topics</option><option value="DISCUSSION">Discussions</option><option value="QNA">Q&A</option></select></label>
        <label>Status<select class="select" v-model="topicStatus"><option value="ALL">All statuses</option><option value="OPEN">Open</option><option value="RESOLVED">Resolved</option><option value="LOCKED">Locked</option></select></label>
        <label>Order<select class="select" v-model="topicOrder"><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label>
      </div>
      <label><input type="checkbox" v-model="unanswered" /> Open Q&A without replies</label>
      <div class="community-actions"><button class="btn btn-primary" type="button" :disabled="loading||pending||serverBusy" @click="searchCourse()">{{serverBusy?'Searching…':'Search entire course'}}</button><button v-if="serverResults!==null||serverBusy" class="btn" type="button" @click="clearServerSearch">Return to loaded topics</button></div>
      <p v-if="serverError" class="notice notice-error" role="alert">{{serverError}}</p>
      <p class="community-count" role="status">Showing {{visibleRoots.length}} of {{filteredRoots.length}} matching conversations {{serverResults!==null?'on this course search page':`(${roots.length} loaded)`}}</p>
      <div class="community-card" v-if="serverResults===null&&!roots.length"><h3>No conversations yet</h3><p>Start a question or discussion for your class.</p></div>
      <div class="community-card" v-else-if="!filteredRoots.length"><h3>No matching conversations</h3><p>Try another search or remove a filter.</p><button class="btn" type="button" @click="topicSearch='';topicKind='ALL';topicStatus='ALL';unanswered=false">Clear filters</button></div>
      <article v-for="topic in visibleRoots" :key="topic.post_id" class="community-card">
        <div class="community-heading"><h3>{{topic.title}}</h3><span>{{topic.post_kind==='QNA'?'Q&A':'Discussion'}} · {{topic.post_status}} · {{topic.reply_count??"?"}} replies</span></div>
        <p class="community-muted">{{topic.author_name}} · {{stamp(topic.created_at)}}</p>
        <p class="community-preserve">{{topic.body}}</p><div v-if="topic.read_status" class="community-actions"><span>Read status: {{topic.read_status}}</span><button v-if="topic.read_status==='unread'" type="button" class="btn" :disabled="pending||loading" @click="acknowledgeTopic(topic.post_id)">Mark current thread read</button></div>
        <div v-if="instructor" class="community-actions"><button v-for="state in ['OPEN','RESOLVED','LOCKED']" :key="state" type="button" class="btn" :disabled="pending||topic.post_status===state" @click="markTopic(topic.post_id,state)">{{state.toLowerCase()}}</button></div>
        <div v-for="answer in children(topic.post_id)" :key="answer.post_id" class="community-reply"><p class="community-muted">{{answer.author_name}} · {{stamp(answer.created_at)}}</p><p class="community-preserve">{{answer.body}}</p></div>
        <div class="community-actions" v-if="topic.reply_count>0||threads[topic.post_id]">
          <span class="community-muted">{{children(topic.post_id).length}} replies loaded<span v-if="!threads[topic.post_id]"> (recent preview)</span></span>
          <button v-if="!threads[topic.post_id]" type="button" class="btn" :disabled="loading||pending||threadBusy[topic.post_id]" @click="loadThread(topic.post_id)">Read thread from beginning</button>
          <button v-else-if="threads[topic.post_id].next!=null" type="button" class="btn" :disabled="loading||pending||threadBusy[topic.post_id]" @click="loadThread(topic.post_id,true)">Load next 50 replies</button>
        </div>
        <form v-if="canPost&&topic.post_status!=='LOCKED'" class="community-reply-form" @submit.prevent="reply(topic.post_id)"><label :for="'reply-'+topic.post_id">Reply</label><textarea :id="'reply-'+topic.post_id" v-model="replies[topic.post_id]" class="textarea" rows="2" maxlength="4000" placeholder="Add an explanation or follow-up…" required /><button class="btn" type="submit" :disabled="pending||loading">Reply</button><button v-if="student&&topic.post_kind==='DISCUSSION'&&String(topic.author_user_id)!==String(auth.state.user?.user_id)" type="button" class="btn" :disabled="pending||loading||!String(replies[topic.post_id]||'').trim()" @click="reply(topic.post_id,true)">Post public peer feedback</button></form>
      </article>
      <button v-if="filteredRoots.length>visibleRoots.length" class="btn" type="button" @click="topicLimit+=20">Show 20 more conversations</button>
      <button v-if="serverResults===null&&nextTopic!=null" type="button" class="btn" :disabled="loading||pending||pagingTopics" @click="olderTopics">{{pagingTopics?'Loading…':'Load older conversations'}}</button>
      <button v-if="serverResults!==null&&serverCursor!=null" class="btn" type="button" :disabled="loading||pending||serverBusy" @click="searchCourse(true)">Next 50 matching conversations</button>
      <p class="community-muted">{{serverResults!==null?'Course search includes all matching topic titles, messages, authors and direct replies. Open a thread to read its replies. Changing filters or refreshing returns to loaded topics.':'Filters apply to loaded conversations until you select Search entire course.'}}</p>
    </section>
    <section v-else-if="mode==='notes'" class="community-stack">
      <p class="notice notice-info">Private to your signed-in account. Unlike browser drafts, these items are stored in Oracle after Migration 18.</p>
      <form class="community-card" @submit.prevent="saveStudy" :inert="pending||loading"><h3>{{editingStudyId ? 'Edit private study item' : 'Save a study item'}}</h3>
        <label>Type<select class="select" v-model="study.item_kind"><option value="NOTE">Note</option><option value="BOOKMARK">Bookmark</option></select></label>
        <label>Title<input class="input" v-model="study.title" maxlength="160" required /></label>
        <label>Notes<textarea class="textarea" v-model="study.body" maxlength="4000" rows="3" /></label>
        <label v-if="study.item_kind==='BOOKMARK'">Internal course link<input class="input" v-model="study.resource_path" :placeholder="'/offerings/'+offeringId+'?tab=materials'" /></label>
        <div class="community-actions"><button type="submit" class="btn btn-primary" :disabled="pending||loading">{{editingStudyId ? 'Save changes' : 'Save study item'}}</button><button v-if="editingStudyId" type="button" class="btn" @click="cancelStudyEdit">Cancel edit</button></div>
      </form>
      <div class="community-filters"><label>Search my items<input class="input" type="search" v-model="studySearch" placeholder="Search title or notes" maxlength="160" /></label><label>Type<select class="select" v-model="studyKind"><option value="ALL">Notes and bookmarks</option><option value="NOTE">Notes</option><option value="BOOKMARK">Bookmarks</option></select></label></div>
      <p class="community-count" role="status">{{filteredItems.length}} of {{items.length}} private items</p>
      <div v-if="!items.length" class="community-card"><h3>No saved notes yet</h3><p>Bookmark a lecture or create revision notes.</p></div>
      <div v-else-if="!filteredItems.length" class="community-card">No items match your filters.</div>
      <article v-for="item in filteredItems" :key="item.item_id" class="community-card"><div class="community-heading"><h3>{{item.title}}</h3><span>{{item.item_kind}}</span></div><p class="community-muted">Updated {{stamp(item.updated_at)}}</p><p class="community-preserve">{{item.body}}</p><div class="community-actions"><RouterLink v-if="courseResourceLink(item.resource_path,offeringId)" class="btn" :to="courseResourceLink(item.resource_path,offeringId)">Open resource</RouterLink><button class="btn" type="button" @click="editStudyItem(item)" :disabled="pending||loading">Edit</button><button class="btn" type="button" @click="removeStudy(item.item_id)" :disabled="pending||loading">Delete</button></div></article>
    </section>
    <OfficialGroups v-else-if="mode==='official'" :key="contextKey" :offering-id="offeringId" :instructor="instructor" :student="student" :assignments="assignments" />
    <section v-else class="community-stack">
      <p class="notice notice-info">Group contributions are practice-only collaboration records. They do not submit individual assignments or write official grades. Instructors can review revisions and provide feedback.</p>
      <form v-if="instructor" class="community-card" @submit.prevent="createTeam" :inert="pending||loading"><h3>Create a practice team</h3><label>Group name<input v-model="teamCreate.team_name" class="input" maxlength="100" required /></label><label>Practice assignment<select v-model="teamCreate.assignment_id" class="select" required><option disabled value="">Choose an assignment</option><option v-for="assignment in practice" :key="assignment.assignment_id" :value="assignment.assignment_id">{{assignment.assignment_title}} (#{{assignment.assignment_id}})</option></select></label><button class="btn btn-primary" type="submit" :disabled="pending||!practice.length">Create team</button><p v-if="!practice.length" class="community-muted">Create a practice assignment first.</p></form>
      <div class="community-card"><h3>Teams {{student?'you belong to':'in this class'}}</h3><div class="community-filters"><label>Find a team<input class="input" type="search" maxlength="160" v-model="teamSearch" placeholder="Team name" /></label><label>Status<select class="select" v-model="teamStatus"><option value="ALL">All teams</option><option value="OPEN">Open</option><option value="ARCHIVED">Archived</option></select></label></div><p class="community-count" role="status">{{filteredTeams.length}} of {{teams.length}} teams</p><p v-if="!teams.length">No accessible teams yet.</p><p v-else-if="!filteredTeams.length">No teams match your filters.</p><div class="community-actions"><button v-for="team in filteredTeams" :key="team.team_id" type="button" class="btn" @click="openTeam(team.team_id)" :disabled="pending||loading">{{team.team_name}} · {{team.team_status}}</button></div></div>
      <div v-if="selectedTeam" class="community-card" :inert="pending||loading"><div class="community-heading"><h3>{{selectedTeam.team.team_name}}</h3><span>{{selectedTeam.team.team_status}}</span></div><p class="community-muted">Practice assignment #{{selectedTeam.team.assignment_id}}</p><h4>Members</h4><div class="community-actions"><span v-for="m in selectedTeam.members" :key="m.student_id" class="community-member">{{m.student_name}} (#{{m.student_id}}) <button v-if="instructor&&!selectedTeam.revisions.length&&selectedTeam.team.team_status==='OPEN'" type="button" @click="removeMember(m.student_id)" aria-label="Remove member">×</button></span></div>
        <form v-if="instructor&&!selectedTeam.revisions.length&&selectedTeam.team.team_status==='OPEN'" class="community-reply-form" @submit.prevent="addMember"><label>Enrolled student ID<input type="number" min="1" class="input" v-model="newMember" required /></label><button class="btn" :disabled="pending||loading">Add member</button></form>
        <form v-if="student&&selectedTeam.team.team_status==='OPEN'" class="community-reply-form" @submit.prevent="submitRevision"><h4>Submit a new practice revision</h4><p class="community-muted">Use project source, notes or a compact project JSON (up to 16,000 characters). A contribution creates a new revision and is not an official assignment submission.</p><textarea v-model="revisionText" class="textarea community-code" maxlength="16000" rows="8" required /><button class="btn btn-primary" :disabled="pending||loading">Save team revision</button></form>
        <h4>Contribution history (latest 20 revisions)</h4><div v-if="!selectedTeam.revisions.length" class="community-muted">No revisions yet.</div><article v-for="r in selectedTeam.revisions" :key="r.revision_id" class="community-revision"><p><strong>Version {{r.version_no}}</strong> · {{r.author_name}} · {{stamp(r.created_at)}}</p><pre>{{r.project_text}}</pre><p v-if="r.review_feedback" class="community-preserve"><strong>Instructor feedback:</strong> {{r.review_feedback}} <span v-if="r.practice_marks!==null&&r.practice_marks!==undefined">· Practice score: {{r.practice_marks}}</span></p><div v-if="instructor"><button type="button" class="btn" @click="feedbackFor=r.revision_id;reviewMarks=r.practice_marks??'';reviewText=r.review_feedback||''">Review revision</button><form v-if="feedbackFor===r.revision_id" @submit.prevent="review(r.revision_id)"><textarea v-model="reviewText" class="textarea" rows="2" maxlength="2000" placeholder="Feedback (no official grade write)" required /><label v-if="selectedTeam.team.practice_max_marks!==null&&selectedTeam.team.practice_max_marks!==undefined">Optional practice score (maximum {{selectedTeam.team.practice_max_marks}})<input type="number" class="input" v-model="reviewMarks" min="0" :max="selectedTeam.team.practice_max_marks" step="0.01" /></label><button class="btn btn-primary" :disabled="pending||loading">Save feedback</button></form></div></article>
        <h4>Activity (latest 30 events)</h4><p v-for="event in selectedTeam.events" :key="event.event_id" class="community-muted">{{stamp(event.created_at)}} · {{event.actor}} · {{event.event_kind}} · {{event.details}}</p>
        <button v-if="instructor&&selectedTeam.team.team_status==='OPEN'" type="button" class="btn" @click="archive">Archive team</button>
      </div>
    </section>
  </div>
</template>
<style scoped>
.community-v15{display:grid;gap:1rem;color:var(--text-primary,#172b47)}.community-head,.community-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;flex-wrap:wrap}.community-head h2,.community-card h3{margin:0 0 .25rem}.community-head p,.community-muted{color:var(--text-secondary,#637086);font-size:.86rem}.community-tabs{display:flex;flex-wrap:wrap;gap:.5rem}.community-tabs button{padding:.55rem .85rem;border:1px solid #8b9db2;background:var(--surface,#fff);color:var(--text-primary,#172b47);border-radius:.65rem;cursor:pointer}.community-tabs button.is-active{background:#2867a8;color:white;border-color:#2867a8}.community-stack{display:grid;gap:1rem}.community-card{padding:1.15rem;border:1px solid var(--border,#cbd5df);border-radius:.85rem;background:var(--surface,#fff);display:grid;gap:.7rem}.community-card label{display:grid;gap:.3rem;font-size:.9rem}.community-card :is(input,textarea,select){width:100%;max-width:100%}.community-actions{display:flex;gap:.45rem;flex-wrap:wrap;align-items:center}.community-reply{margin-left:1rem;border-left:3px solid #94b5d6;padding:.5rem .75rem;background:var(--surface-alt,#f4f7fb)}.community-reply-form{display:grid;gap:.5rem;margin-top:.4rem}.community-preserve{white-space:pre-wrap;overflow-wrap:anywhere}.community-member{display:inline-flex;gap:.4rem;align-items:center;padding:.3rem .65rem;background:var(--surface-alt,#edf2f8);border-radius:.5rem}.community-member button{border:0;background:none;cursor:pointer}.community-revision{border:1px solid var(--border,#cbd5df);border-radius:.5rem;padding:.75rem;display:grid;gap:.5rem}.community-revision pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto;font-size:.8rem}.community-code{font:13px ui-monospace,monospace}
.community-filters{display:flex;gap:.7rem;align-items:end;flex-wrap:wrap;border:1px solid var(--border,#cbd5df);border-radius:.75rem;background:var(--surface,#fff);padding:.8rem}.community-filters label{display:grid;gap:.35rem;flex:1 1 180px;font-size:.83rem}.community-filters label:first-child{flex:2 1 260px}.community-count{font-size:.82rem;color:var(--text-secondary,#64748b);margin:0}.community-v15 :is(button,input,select,textarea):focus-visible{outline:3px solid #3b82f6;outline-offset:2px}
</style>
