// Convenience state only. Official assessments, marks and submissions remain in Oracle.
const PREFIX = 'edusphere_studio_v1'
const safeKey = (username) => `${PREFIX}:${String(username || 'guest').replace(/[^a-zA-Z0-9_.-]/g, '_').slice(0, 100)}`

export function loadWorkspace(username) {
  try {
    const value = JSON.parse(localStorage.getItem(safeKey(username)) || '{}')
    return {
      pins: Array.isArray(value.pins) ? value.pins.map(String).slice(0, 100) : [],
      tasks: Array.isArray(value.tasks) ? value.tasks.filter(t => t && typeof t.title === 'string').slice(0, 100) : [],
      recent: value.recent && typeof value.recent === 'object' ? value.recent : null,
      notes: value.notes && typeof value.notes === 'object' && !Array.isArray(value.notes) ? value.notes : {},
    }
  } catch { return { pins: [], tasks: [], recent: null, notes: {} } }
}
export function saveWorkspace(username, next) {
  try { localStorage.setItem(safeKey(username), JSON.stringify(next)); return true }
  catch { return false }
}
export function togglePinned(username, offeringId) {
  const state = loadWorkspace(username)
  const id = String(offeringId)
  state.pins = state.pins.includes(id) ? state.pins.filter(x => x !== id) : [...state.pins, id]
  saveWorkspace(username, state)
  window.dispatchEvent(new Event('edusphere:workspace-changed'))
  return state.pins
}
export function rememberCourse(username, course) {
  if (!course || !Number.isInteger(Number(course.offering_id)) || Number(course.offering_id) <= 0) return
  const state = loadWorkspace(username)
  state.recent = { offering_id: Number(course.offering_id), course_code: String(course.course_code || ''), course_name: String(course.course_name || 'Class workspace').slice(0, 120) }
  saveWorkspace(username, state)
  window.dispatchEvent(new Event('edusphere:workspace-changed'))
}
export function persistTasks(username, tasks) {
  const state = loadWorkspace(username)
  state.tasks = tasks.slice(0, 100)
  return saveWorkspace(username, state)
}
