<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {drawerTabTarget,visibleDrawerControls} from '../utils/preview5dNavigation.js'
import { useRoute } from 'vue-router'
import { auth } from '../stores/auth.js'
import {teaching} from '../services/teaching.js'
import {getAuthEpoch} from '../services/http.js'
import StudioCommandPalette from './StudioCommandPalette.vue'
import { loadWorkspace } from '../utils/learningWorkspace.js'
import {loadPreferences,savePreferences,applyPreferences} from '../utils/phase24Preferences.js'
import {loadNavigationProfile,saveNavigationProfile,visibleNavigation} from '../utils/navigationProfile.js'

const route = useRoute()
const institutionName=ref('');let brandGeneration=0
async function loadBrand(){const g=++brandGeneration,u=auth.state.user,e=getAuthEpoch();institutionName.value='';if(!u)return;try{const data=await teaching.capabilities();if(g===brandGeneration&&u===auth.state.user&&e===getAuthEpoch()&&typeof data.institution_name==='string'&&data.institution_name.length<=80)institutionName.value=data.institution_name}catch{/* Default branding is always available. */}}
watch(()=>auth.state.user,loadBrand,{flush:'sync'});onMounted(loadBrand);onUnmounted(()=>{brandGeneration++;institutionName.value=''})
const mobileOpen = ref(false)
const mobileViewport=ref(false), sidebar=ref(null), menuButton=ref(null), drawerClose=ref(null)
let viewportQuery, drawerGeneration=0
function syncViewport(){mobileViewport.value=viewportQuery.matches;if(!mobileViewport.value)mobileOpen.value=false}
function drawerKeys(event){
  if(!mobileOpen.value||event.key!=='Tab')return
  const target=drawerTabTarget(visibleDrawerControls(sidebar.value),document.activeElement,event.shiftKey)
  if(target){event.preventDefault();target.focus()}
}
watch(mobileOpen,async opened=>{
  const generation=++drawerGeneration
  await nextTick()
  if(generation!==drawerGeneration)return
  if(opened&&mobileViewport.value)drawerClose.value?.focus()
  else if(mobileViewport.value&&!commandOpen.value)menuButton.value?.focus()
})
const commandOpen = ref(false)
const dark = ref(false)
const compact = ref(false)
const online = ref(true)
const workspace = ref(loadWorkspace(auth.state.user?.username))
const username = computed(() => auth.state.user?.username || 'Member')
const role = computed(() => auth.state.user?.role || 'STUDENT')
const roleLabel = computed(() => ({STUDENT:'Student',INSTRUCTOR:'Instructor',ADMIN:'Administrator'})[role.value] || 'Member')
const home = computed(() => ({STUDENT:'/student/dashboard',INSTRUCTOR:'/instructor/dashboard',ADMIN:'/admin/dashboard'})[role.value])
const links = computed(() => {
  const shared = [{to:'/academic-productivity',label:'Academic productivity',icon:'▤',group:'Explore'},{to:'/web-studio',label:'Web Studio',icon:'⌘',group:'Explore'}, {to:'/catalog',label:'Course catalog',icon:'▦',group:'Explore'}, {to:'/drafts',label:'Saved drafts',icon:'✎',group:'Explore'},{to:'/search',label:'Universal search',icon:'⌕',group:'Explore'},{to:'/notifications',label:'Notifications',icon:'◉',group:'Explore'},{to:'/profile',label:'My profile',icon:'◎',group:'Account'}]
  if (role.value === 'STUDENT') return [
    {to:home.value,label:'My dashboard',icon:'⌂',group:'LEARNING'},
    {to:'/university-center',label:'Registration center',icon:'▦',group:'ACADEMICS'},
    {to:'/student/planner',label:'Study planner',icon:'◷',group:'LEARNING'},
    {to:'/student/focus',label:'Focus studio',icon:'✳',group:'LEARNING'},
    {to:'/student/performance',label:'My performance',icon:'↗',group:'ACADEMICS'},
    {to:'/student/attendance',label:'Attendance',icon:'◉',group:'ACADEMICS'},
    {to:'/student/quiz-attempts',label:'Quiz history',icon:'✓',group:'ACADEMICS'},
    {to:'/student/recovery',label:'Submission recovery',icon:'↻',group:'ACADEMICS'},
    ...shared,
  ]
  if (role.value === 'INSTRUCTOR') return [
    {to:home.value,label:'Teaching overview',icon:'⌂',group:'TEACHING'},
    {to:'/university-center',label:'Assessment quality',icon:'✓',group:'TEACHING'},
    {to:'/question-bank',label:'Question bank',icon:'◇',group:'TEACHING'},
    {to:'/instructor/teaching-queue',label:'Teaching queue',icon:'☷',group:'TEACHING'},
    {to:'/instructor/grading-center',label:'Grading center',icon:'✓',group:'ASSESSMENT'},
    {to:'/instructor/assessment-planner',label:'Assessment planner',icon:'▤',group:'ASSESSMENT'},
    {to:'/academic-suite',label:'Academic workflows',icon:'☷',group:'ASSESSMENT'},
    ...shared,
  ]
  return [
    {to:home.value,label:'Administration',icon:'⌂',group:'MANAGE'},
    {to:'/university-center',label:'University operations',icon:'▦',group:'MANAGE'},
    {to:'/admin/management',label:'Academic Setup',icon:'⚙',group:'MANAGE'},
    {to:'/admin/reports',label:'Reports',icon:'↗',group:'QUALITY & OPERATIONS'},
    {to:'/admin/operations',label:'Operations',icon:'◉',group:'QUALITY & OPERATIONS'},
    {to:'/admin/readiness',label:'College readiness',icon:'✓',group:'QUALITY & OPERATIONS'},
    {to:'/admin/semester-planner',label:'Semester planner',icon:'▦',group:'MANAGE'},
    {to:'/question-bank',label:'Question bank',icon:'◇',group:'MANAGE'},
    {to:'/academic-suite',label:'Grade approvals',icon:'☷',group:'MANAGE'},
    ...shared,
  ]
})
const navFilter=ref('')
const navigationProfile=ref(loadNavigationProfile(username.value,role.value))
const filteredLinks=computed(()=>visibleNavigation(links.value,{profile:navigationProfile.value,query:navFilter.value,path:route.path}))
function changeNavigation(){navigationProfile.value=saveNavigationProfile(username.value,role.value,navigationProfile.value==='all'?'core':'all')}
const sections = computed(() => [...new Set(filteredLinks.value.map(x=>x.group))].map(group => ({name:group,items:filteredLinks.value.filter(x=>x.group===group)})))
const activeTitle = computed(() => links.value.find(x => x.to === route.path)?.label || (route.path.startsWith('/offerings/') ? 'Class workspace' : route.path.startsWith('/student/quizzes/') ? 'Quiz attempt' : 'EduSphere'))
const guideOpen = ref(false)
const routeGuide = computed(() => route.path.includes('question-bank') ? 'Author questions, validate correct answers and attach only reviewed items to quizzes.' : route.path.includes('web-studio') ? 'Scratch projects are local until saved. Use Compile & Run for supported languages; framework preview requires a trusted builder.' : route.path.startsWith('/offerings/') ? 'Use course tabs for lessons, submissions, attendance and learning resources. Permissions depend on enrollment and role.' : route.path.includes('search') ? 'Search covers only content your account can access. Unpublished answers and hidden coding tests are excluded.' : 'Use Ctrl+K to jump to a page, or Universal search to find your authorized learning content.')
const today = new Date().toLocaleDateString(undefined,{weekday:'short',month:'short',day:'numeric'})
function isActive(to) { return route.path === to || (to !== '/' && route.path.startsWith(to + '/')) }
function refresh() { workspace.value = loadWorkspace(auth.state.user?.username) }
function openPalette() { mobileOpen.value = false; refresh(); commandOpen.value = true }
function syncPreferences(){ const p=loadPreferences(username.value);dark.value=p.theme==='dark';compact.value=p.density==='compact';applyPreferences(document.documentElement,p) }
function toggleDensity() { savePreferences(username.value,{density:compact.value?'comfortable':'compact'});syncPreferences() }
function toggleTheme() { savePreferences(username.value,{theme:dark.value?'light':'dark'});syncPreferences() }
function onPreferenceChange(){syncPreferences()}
function shortcut(event) {
  if(document.querySelector('dialog[open]'))return
  const el = event.target
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); if(commandOpen.value)commandOpen.value=false;else openPalette();return }
  if (event.key === 'Escape') { commandOpen.value = false; mobileOpen.value = false;return }
  if (event.key === '/' && !event.ctrlKey && !event.metaKey && !['INPUT','TEXTAREA','SELECT'].includes(el?.tagName) && !el?.isContentEditable) {event.preventDefault(); openPalette()}
}
function updateConnectivity() { online.value = navigator.onLine }
watch(() => route.fullPath, () => {mobileOpen.value = false;commandOpen.value=false;navFilter.value='';refresh()})
watch([username,role], () => {navFilter.value='';navigationProfile.value=loadNavigationProfile(username.value,role.value);refresh();syncPreferences()})
onMounted(() => {
  viewportQuery=window.matchMedia('(max-width: 800px)');syncViewport();viewportQuery.addEventListener('change',syncViewport)
  syncPreferences()
  updateConnectivity()
  window.addEventListener('keydown',shortcut)
  window.addEventListener('online',updateConnectivity)
  window.addEventListener('offline',updateConnectivity)
  window.addEventListener('edusphere:workspace-changed',refresh)
  window.addEventListener('edusphere:display-changed',onPreferenceChange)
})
onUnmounted(() => {
  drawerGeneration++;viewportQuery?.removeEventListener('change',syncViewport)
  window.removeEventListener('keydown',shortcut)
  window.removeEventListener('online',updateConnectivity)
  window.removeEventListener('offline',updateConnectivity)
  window.removeEventListener('edusphere:workspace-changed',refresh)
  window.removeEventListener('edusphere:display-changed',onPreferenceChange)
})
</script>
<template>
  <a :inert="mobileOpen||commandOpen" class="atlas-skip-link" href="#edusphere-main-content">Skip to main content</a>
  <div class="app-layout studio-shell" :class="{'studio-compact':compact}">
    <button v-if="mobileOpen" type="button" class="mobile-backdrop" aria-label="Close navigation" tabindex="-1" @click="mobileOpen=false"></button>
    <aside id="atlas-main-navigation" ref="sidebar" class="sidebar studio-sidebar" :class="{'sidebar-open':mobileOpen}" :inert="commandOpen||(mobileViewport&&!mobileOpen)" :role="mobileOpen?'dialog':undefined" :aria-modal="mobileOpen?'true':undefined" aria-label="Workspace navigation" @keydown="drawerKeys">
      <button v-if="mobileOpen" ref="drawerClose" type="button" class="atlas-drawer-close" @click="mobileOpen=false">Close navigation ×</button>
      <RouterLink class="brand studio-brand" :to="home" @click="mobileOpen=false"><span class="brand-mark">e<span class="studio-mark-dot">.</span></span><span><strong>{{institutionName||'edusphere'}}</strong><small>{{institutionName?'EDUSPHERE ATLAS':'YOUR LEARNING OS'}}</small></span></RouterLink>
      <div class="role-chip"><span class="studio-live-dot"></span>{{roleLabel}} workspace</div>
      <div class="studio-navigation"><div class="phase49-nav-search"><button type="button" class="atlas-nav-mode" :aria-pressed="navigationProfile==='all'" @click="changeNavigation">{{navigationProfile==='all'?'All tools shown':'Core navigation'}} · {{navigationProfile==='all'?'Show fewer':'Show all'}}</button><small>Search and Ctrl+K always include all authorized pages.</small></div><label class="phase49-nav-search"><span>Find a page</span><input v-model="navFilter" type="search" placeholder="Filter navigation…" aria-label="Filter navigation pages"></label><p v-if="!sections.length" class="phase49-nav-search">No matching pages.</p>
        <div v-for="group in sections" :key="group.name" class="studio-nav-group">
          <div class="studio-nav-label">{{group.name}}</div>
          <nav class="side-nav" :aria-label="group.name"><RouterLink v-for="link in group.items" :key="link.to" :to="link.to" :class="{active:isActive(link.to)}" @click="mobileOpen=false"><span class="nav-icon" aria-hidden="true">{{link.icon}}</span><span>{{link.label}}</span><span v-if="isActive(link.to)" class="studio-nav-current" aria-hidden="true">•</span></RouterLink></nav>
        </div>
      </div>
      <RouterLink v-if="workspace.recent?.offering_id" class="studio-side-continue" :to="`/offerings/${workspace.recent.offering_id}`" @click="mobileOpen=false"><span class="studio-side-eyebrow">CONTINUE WHERE YOU LEFT OFF</span><strong>{{workspace.recent.course_name}}</strong><span>{{workspace.recent.course_code || 'Course'}} <span aria-hidden="true">↗</span></span></RouterLink>
      <div class="studio-sidebar-bottom"><div class="user-mini"><div class="avatar" aria-hidden="true">{{username.slice(0,1).toUpperCase()}}</div><div class="studio-user-text"><strong>{{username}}</strong><span>{{roleLabel}}</span></div><button class="studio-logout" type="button" aria-label="Sign out" title="Sign out" @click="auth.logout()">↗</button></div></div>
    </aside>
    <div class="app-main studio-main" :inert="mobileOpen||commandOpen">
      <header class="topbar studio-topbar">
        <button ref="menuButton" type="button" class="mobile-menu" aria-controls="atlas-main-navigation" aria-label="Open menu" :aria-expanded="mobileOpen" @click="mobileOpen=true">☰</button>
        <div class="studio-page-label"><span>YOUR WORKSPACE /</span><strong><slot name="title">{{activeTitle}}</slot></strong></div>
        <div class="topbar-actions studio-header-actions"><span class="studio-header-date">{{today}}</span><button type="button" class="studio-search-launch" aria-label="Search pages, keyboard shortcut Control K" @click="openPalette"><span class="atlas-search-glyph" aria-hidden="true">⌕</span><span>Jump to anything</span><kbd>Ctrl K</kbd></button><button type="button" class="studio-density-btn" :aria-expanded="guideOpen" aria-label="Help with this page" title="Page help" @click="guideOpen=!guideOpen">?</button><button type="button" class="studio-density-btn" :aria-pressed="compact" :aria-label="compact ? 'Comfortable spacing' : 'Compact spacing'" @click="toggleDensity">{{compact ? '▣' : '▤'}}</button><button type="button" class="studio-theme-btn" :aria-label="dark ? 'Switch to light mode' : 'Switch to dark mode'" :aria-pressed="dark" @click="toggleTheme">{{dark ? '☀' : '☾'}}</button><span v-if="!online" class="studio-offline" role="status">Offline</span><slot name="actions"/></div>
      </header>
      <p v-if="guideOpen" class="p24-context-help" role="status">{{routeGuide}} <button type="button" aria-label="Dismiss page help" @click="guideOpen=false">×</button></p>
      <main id="edusphere-main-content" tabindex="-1" class="page-content studio-page"><slot /></main>
      <footer class="studio-footer">EDUSPHERE <span>Independent learning, beautifully organized.</span> <span>2026</span></footer>
    </div>
    <StudioCommandPalette :open="commandOpen" :links="links" :recent="workspace.recent" @close="commandOpen=false" />
  </div>
</template>

<style scoped>
.phase49-nav-search{display:grid;gap:.35rem;padding:.5rem .75rem;font-size:.8rem;color:inherit}.phase49-nav-search input{width:100%;min-width:0;box-sizing:border-box;border:1px solid #94a3b8;border-radius:7px;padding:.55rem;background:transparent;color:inherit}.phase49-nav-search input::placeholder{color:inherit;opacity:.7}.phase49-nav-search input:focus-visible{outline:2px solid #38bdf8;outline-offset:2px}
.atlas-nav-mode{background:transparent;color:inherit;border:1px solid #94a3b8;border-radius:7px;padding:.55rem;text-align:left;cursor:pointer}.atlas-nav-mode:focus-visible{outline:2px solid #38bdf8;outline-offset:2px}
</style>
