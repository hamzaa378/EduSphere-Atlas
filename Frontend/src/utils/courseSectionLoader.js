// The course hero needs only these three lists; other tabs own their data needs.
const summary = ['Assignments', 'Quizzes', 'Materials']
const staff = role => role === 'INSTRUCTOR' || role === 'ADMIN'
export function requiredCourseSections(tab, role) {
  switch (tab) {
    case 'materials': return ['Materials']
    case 'announcements': return ['Announcements']
    case 'sessions': return ['Sessions']
    case 'exams': return ['Exams']
    case 'quizzes': return ['Quizzes']
    case 'assignments':
    case 'community': return staff(role) ? ['Assignments', 'Roster'] : ['Assignments']
    case 'roster': return staff(role) ? ['Roster', 'Assignments'] : []
    case 'record-attendance': return staff(role) ? ['Sessions', 'Roster'] : []
    case 'attendance': return role === 'STUDENT' ? ['Attendance'] : []
    default: return []
  }
}
export function plannedCourseSections(tab, role) {
  return [...new Set([...requiredCourseSections(tab, role), ...summary])]
}

// One coordinator per authorized workspace generation. No global cache.
// Reads remain valid on tab switches, but are aborted and ignored on context reset.
export function createCourseSectionLoader({ fetchers, current, onState, onValue, signal }) {
  const state = new Map()
  const pending = new Map()
  const valid = () => !signal.aborted && current()
  function ensure(label, retry = false) {
    if (!valid() || !Object.hasOwn(fetchers, label)) return Promise.resolve()
    if (pending.has(label)) return pending.get(label)
    if (state.get(label) === 'ready' || (state.get(label) === 'error' && !retry)) return Promise.resolve()
    state.set(label, 'loading')
    onState(label, 'loading')
    const job = Promise.resolve().then(() => {
      if (valid()) return fetchers[label](signal)
    }).then(value => {
      if (!valid()) return
      onValue(label, value)
      state.set(label, 'ready')
      onState(label, 'ready')
    }).catch(error => {
      if (!valid()) return
      state.set(label, 'error')
      onState(label, 'error', error)
    }).finally(() => pending.delete(label))
    pending.set(label, job)
    return job
  }
  return { ensure }
}
