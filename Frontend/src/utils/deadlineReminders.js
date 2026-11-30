// Pure schedule helpers: no question answers, codes or hidden tests are handled.
const validKinds = new Set(['ASSIGNMENT', 'QUIZ_OPEN', 'QUIZ_CLOSE', 'EXAM'])
export function normalizeSchedule(events, now = new Date()) {
  if (!Array.isArray(events)) return []
  return events.filter(event => event && validKinds.has(event.kind) &&
      typeof event.title === 'string' && typeof event.id === 'string' &&
      Number.isFinite(new Date(event.at).getTime()) &&
      new Date(event.at).getTime() >= now.getTime() - 86_400_000)
    .map(event => ({
      id: String(event.id), offeringId: Number(event.offering_id), kind: event.kind, name: event.title,
      at: event.at, all_day: !!event.all_day,
      course: String(event.course_code || ''),
      progress: ['SUBMISSION_RECORDED','STARTED_OR_DRAFT','NO_SUBMISSION_RECORDED','SCHEDULE_ONLY'].includes(event.progress) ? event.progress : 'UNKNOWN',
      is_practice: event.is_practice === true,
      individual_extension: event.individual_extension === true,
      to: `/offerings/${Number(event.offering_id)}?tab=${event.kind === 'ASSIGNMENT' ? 'assignments' : event.kind.startsWith('QUIZ') ? 'quizzes' : 'exams'}`,
    }))
    .filter(event => Number.isSafeInteger(event.offeringId) && event.offeringId>0 && /^\/offerings\/[1-9]\d*\?/.test(event.to))
    .sort((a, b) => new Date(a.at) - new Date(b.at))
}
export function dueSoon(events, now = new Date(), hours = 24) {
  const start = now.getTime(), end = start + hours * 60 * 60 * 1000
  return events.filter(event => !event.all_day && new Date(event.at).getTime() >= start &&
    new Date(event.at).getTime() <= end)
}
// Stable ID for one deadline: never use a notification count as an integrity signal.
export function reminderKey(event) { return `${event.id}:${event.at}` }
export function reminderCandidates(events, seen = new Set(), now = new Date()) {
  return dueSoon(events, now).filter(event => !seen.has(reminderKey(event)))
}
