<script setup>
import { computed } from 'vue'
import StatusBadge from './StatusBadge.vue'
const props = defineProps({
  offering: {type:Object,required:true},
  assignments:{type:Array,default:()=>[]},
  quizzes:{type:Array,default:()=>[]},
  materials:{type:Array,default:()=>[]},
  announcements:{type:Array,default:()=>[]},
  isStudent:Boolean,
  isInstructor:Boolean,
})
const emit=defineEmits(['navigate'])
const practiceAssignments=computed(()=>props.assignments.filter(a=>a.is_practice==='Y'))
const practiceQuizzes=computed(()=>props.quizzes.filter(q=>q.is_practice==='Y'))
const gradedCount=computed(()=>props.assignments.length+props.quizzes.length-practiceAssignments.value.length-practiceQuizzes.value.length)
const upcoming=computed(()=>{
  const now=Date.now()
  return props.assignments
    .filter(a=>a.due_date&&Number.isFinite(Date.parse(a.due_date))&&Date.parse(a.due_date)>=now)
    .sort((a,b)=>Date.parse(a.due_date)-Date.parse(b.due_date))[0]||null
})
const formattedDue=computed(()=>upcoming.value ? new Date(upcoming.value.due_date).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'}) : '')
const code=computed(()=>props.offering.course_code||'COURSE')
</script>
<template>
  <section class="atlas-course-hero" aria-labelledby="atlas-course-title">
    <div class="atlas-hero-mesh" aria-hidden="true"><span></span><span></span><span></span></div>
    <div class="atlas-hero-main">
      <div class="atlas-hero-top"><span class="atlas-overline">EDUSPHERE / CLASS STUDIO</span><StatusBadge :value="offering.offering_status" /></div>
      <div class="atlas-hero-symbol" aria-hidden="true">{{code.slice(0,2)}}</div>
      <p class="atlas-course-code">{{code}} · SECTION {{offering.section_code || '—'}}</p>
      <h1 id="atlas-course-title">{{offering.course_name||'Course workspace'}}</h1>
      <p class="atlas-course-desc">{{isStudent?'Your lessons, practice scores and progress, organized around this class.':'Teach, review and guide this class from one organized studio.'}}</p>
      <div class="atlas-hero-actions">
        <button type="button" class="atlas-primary-action" @click="emit('navigate','assignments')">{{isStudent?'My assignments':'Review assignments'}} <span aria-hidden="true">↗</span></button>
        <button type="button" class="atlas-outline-action" @click="emit('navigate','quizzes')">{{isStudent?'Practice quizzes':'Manage quizzes'}} <span aria-hidden="true">→</span></button>
      </div>
    </div>
    <aside class="atlas-hero-aside" aria-label="Course activity summary">
      <p class="atlas-aside-title">AT A GLANCE</p>
      <div class="atlas-metrics">
        <button type="button" @click="emit('navigate','assignments')"><strong>{{practiceAssignments.length}}</strong><span>Practice assignments</span></button>
        <button type="button" @click="emit('navigate','quizzes')"><strong>{{practiceQuizzes.length}}</strong><span>Practice quizzes</span></button>
        <button type="button" @click="emit('navigate','materials')"><strong>{{materials.length}}</strong><span>Course resources</span></button>
        <button type="button" @click="emit('navigate','overview')"><strong>{{gradedCount}}</strong><span>Graded activities</span></button>
      </div>
      <div v-if="upcoming" class="atlas-next-deadline"><span>UP NEXT</span><strong>{{upcoming.assignment_title}}</strong><small>Due {{formattedDue}}</small></div>
      <div v-else class="atlas-next-deadline"><span>UP NEXT</span><strong>No upcoming assignment deadline</strong><small>Check course activities for new work.</small></div>
    </aside>
  </section>
  <div class="atlas-course-notice" role="note">
    <span class="atlas-course-notice-icon" aria-hidden="true">◇</span>
    <div><strong>Two different kinds of progress.</strong> Practice scores are shown only in this class. Graded assessment results remain in the official performance and GPA system.</div>
    <button type="button" @click="emit('navigate','quizzes')">Explore practice <span aria-hidden="true">→</span></button>
  </div>
</template>
