// Browser-only conveniences; academic records and marks always come from the API.
// No passwords, tokens, or assessment answers belong in this store.
import { computed, ref } from 'vue'
import { auth } from '../stores/auth.js'

export function currentWorkspaceUser() {
  return String(auth.state.user?.username || 'guest').toLowerCase().replace(/[^a-z0-9_.-]/g, '_')
}
export function workspaceKey(name) { return `edusphere:vnext:${currentWorkspaceUser()}:${name}` }
export function readWorkspace(name, fallback) {
  try {
    const item = localStorage.getItem(workspaceKey(name))
    return item === null ? fallback : JSON.parse(item)
  } catch { return fallback }
}
export function writeWorkspace(name, value) {
  try { localStorage.setItem(workspaceKey(name), JSON.stringify(value)); return true } catch { return false }
}
export function usePinnedCourses() {
  const ids = ref(readWorkspace('pins', []))
  const pins = computed(() => Array.isArray(ids.value) ? ids.value : [])
  function has(id) { return pins.value.includes(String(id)) }
  function toggle(id) {
    const key = String(id)
    ids.value = has(key) ? pins.value.filter(x => x !== key) : [...pins.value, key]
    writeWorkspace('pins', ids.value)
  }
  return { pins, has, toggle }
}
