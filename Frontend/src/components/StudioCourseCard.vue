<script setup>
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import StatusBadge from './StatusBadge.vue'
const props = defineProps({ course: { type: Object, required: true }, pinned: Boolean, manage: Boolean })
const emit = defineEmits(['toggle-pin'])
const offeringId = computed(() => props.course.offering_id)
const gradientClass = computed(() => `studio-cover-${Math.abs(Number(offeringId.value) || 0) % 5}`)
</script>
<template>
  <article class="studio-course-card">
    <div class="studio-course-cover" :class="gradientClass">
      <span class="studio-cover-pattern" aria-hidden="true">✳</span>
      <span class="studio-course-cover-code">{{ course.course_code || 'COURSE' }}</span>
      <button type="button" class="studio-pin" :aria-label="pinned ? 'Unpin course' : 'Pin course'" :aria-pressed="pinned" @click="emit('toggle-pin', offeringId)">{{ pinned ? '★' : '☆' }}</button>
    </div>
    <div class="studio-course-body">
      <div class="studio-course-sub">{{ manage ? 'Teaching' : 'Enrolled' }} · Section {{ course.section_code || '—' }}</div>
      <h3>{{ course.course_name }}</h3>
      <div class="studio-course-foot">
        <StatusBadge :value="course.offering_status || course.enrollment_status || 'OPEN'" />
        <RouterLink :to="`/offerings/${offeringId}`" class="studio-open-link">{{ manage ? 'Manage class' : 'Continue class' }} <span aria-hidden="true">↗</span></RouterLink>
      </div>
    </div>
  </article>
</template>
