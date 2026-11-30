<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
const props = defineProps({ open: Boolean, links: { type: Array, default: () => [] }, recent: { type: Object, default: null } })
const emit = defineEmits(['close'])
const search = ref('')
const activeIndex=ref(0)
const input = ref(null)
const dialog = ref(null)
let previousFocus=null, focusGeneration=0
const router = useRouter()
const all = computed(() => {
  const nav = props.links.filter(x=>x.to!=='/search').map(x => ({ to: x.to, label: x.label, detail: 'Navigate' }))
  if (props.recent?.offering_id) nav.unshift({ to: `/offerings/${props.recent.offering_id}`, label: props.recent.course_name || 'Last class', detail: 'Continue learning' })
  nav.unshift({to:'/search',label:'Search course content',detail:'Cross-course search · lessons, tasks and materials'})
  return nav
})
const filtered = computed(() => all.value.filter(x => `${x.label} ${x.detail}`.toLowerCase().includes(search.value.toLowerCase().trim())))
watch(() => props.open, async (value) => {
  const generation=++focusGeneration
  if(value){previousFocus=document.activeElement;search.value='';activeIndex.value=0;await nextTick();if(generation===focusGeneration&&props.open)input.value?.focus()}
  else {await nextTick();if(generation===focusGeneration&&!props.open){if(previousFocus?.isConnected&&!previousFocus.closest('[inert]'))previousFocus.focus();else document.querySelector('#edusphere-main-content')?.focus();previousFocus=null}}
})
watch(search,()=>{activeIndex.value=0})
watch(filtered,items=>{activeIndex.value=Math.min(activeIndex.value,Math.max(0,items.length-1))})
watch(activeIndex,async()=>{await nextTick();dialog.value?.querySelector('.is-keyboard-active')?.scrollIntoView({block:'nearest'})})
function choose(to) { router.push(to); emit('close') }
function keys(e) {
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();emit('close');return}
  if(e.key==='Tab'){
    const controls=[...dialog.value.querySelectorAll('input:not([disabled]),button:not([disabled])')]
    if(!controls.length)return
    const first=controls[0],last=controls.at(-1)
    if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
    else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
    return
  }
  if(e.key==='ArrowDown' || e.key==='ArrowUp'){
    if(!filtered.value.length)return
    e.preventDefault()
    const amount=e.key==='ArrowDown'?1:-1
    activeIndex.value=(activeIndex.value+amount+filtered.value.length)%filtered.value.length
    return
  }
  if(e.key==='Enter' && e.target?.tagName!=='BUTTON' && filtered.value.length){
    e.preventDefault();choose(filtered.value[Math.min(activeIndex.value,filtered.value.length-1)].to)
  }
}
</script>
<template>
  <div v-if="open" class="studio-modal-shade" @mousedown.self="emit('close')" @keydown="keys">
    <section ref="dialog" class="studio-command" role="dialog" aria-modal="true" aria-label="Search EduSphere pages">
      <div class="studio-command-field"><span aria-hidden="true">⌕</span><input ref="input" v-model="search" type="search" aria-controls="studio-command-results" placeholder="Search your workspace…" aria-label="Search pages and classes"><kbd>ESC</kbd></div>
      <div class="studio-command-caption">JUMP TO <span role="status">{{filtered.length}} results</span> <button type="button" class="btn btn-soft btn-sm" @click="emit('close')">Close</button></div>
      <div id="studio-command-results" class="studio-command-results">
        <button v-for="(item,i) in filtered" :key="item.to" type="button" class="studio-command-option" :class="{'is-keyboard-active':i===activeIndex}" :aria-current="i===activeIndex?'true':undefined" @mouseenter="activeIndex=i" @click="choose(item.to)"><span class="studio-command-glyph">↗</span><span><strong>{{ item.label }}</strong><small>{{ item.detail }}</small></span><span class="studio-command-right">↵</span></button>
        <p v-if="!filtered.length" class="studio-command-empty">No matches. Try a page name or class title.</p>
      </div>
      <div class="studio-command-hint">↑ / ↓ to select · Enter to open · Escape to close</div>
    </section>
  </div>
</template>

<style scoped>
.studio-command-option.is-keyboard-active{outline:2px solid #19a7a0;outline-offset:-2px;background:rgba(35,164,156,.12)}
</style>
