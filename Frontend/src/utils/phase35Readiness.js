/**
 * Institutional operational review built from existing administrator-only,
 * aggregate API snapshots. This module never handles academic row-level data.
 * It cannot certify availability, backup restorability, or regulatory compliance.
 */
export const REVIEW_BASELINE_TABLES = 56
const MAX_OFFERINGS = 1200
const MAX_FINDINGS = 250

function safeCount(v) {
  if (v == null || typeof v === 'boolean' || (typeof v === 'string' && !v.trim()) || !['number','string'].includes(typeof v)) return null
  const n = Number(v)
  return Number.isSafeInteger(n) && n >= 0 ? n : null
}
function result(code, label, status, detail, count = null) {
  return { code, label, status, detail, count }
}

export function buildInstitutionReadiness(operations, semester) {
  const checks = []
  const opChecks = Array.isArray(operations?.checks) ? operations.checks : []
  const table = opChecks.find(c => c?.name === 'Visible application table inventory') || opChecks.find(c => c?.name === 'Visible application tables')
  const objects = opChecks.find(c => c?.name === 'Visible invalid objects')
  const tableCount = safeCount(table?.value)
  const invalidCount = safeCount(objects?.value)
  const visibility = operations?.schema_visibility
  const knownCounts = {'26':56, '27':57, '28 or 29':61, '30':62, '31':64, '32':67}
  const matchingVisibility = visibility && Object.hasOwn(knownCounts, visibility.visible_stage) &&
    knownCounts[visibility.visible_stage] === tableCount && safeCount(visibility.visible_table_count) === tableCount
  // New endpoint must provide consistent exact-inventory metadata. The legacy
  // count-only response retains its old baseline behavior, never blesses extensions.
  const schemaStatus = tableCount === null ? 'UNKNOWN' : visibility || table?.name === 'Visible application table inventory'
    ? matchingVisibility && visibility.status === 'PASS' && table.status === 'PASS' ? 'PASS' : 'REVIEW'
    : tableCount === REVIEW_BASELINE_TABLES && (!table.status || table.status === 'PASS') ? 'PASS' : 'REVIEW'
  checks.push(result('SCHEMA', 'Visible application schema', schemaStatus,
    'Checks only Oracle metadata visible to the application account, not a certified owner audit. Visible family: '+(matchingVisibility ? visibility.visible_stage : 'not established')+'.', tableCount))
  checks.push(result('OBJECTS', 'Invalid Oracle objects', invalidCount === null ? 'UNKNOWN' : invalidCount === 0 ? (!objects.status || objects.status === 'PASS' ? 'PASS' : 'REVIEW') : 'ACTION',
    'Full owner-level database verification is a separate release step.', invalidCount))

  const offerings = Array.isArray(semester?.offerings) ? semester.offerings : null
  const findings = Array.isArray(semester?.findings) ? semester.findings : null
  const valid = Boolean(semester?.read_only && offerings && findings && offerings.length <= MAX_OFFERINGS && findings.length <= MAX_FINDINGS)
  if (!valid) {
    checks.push(result('COURSES', 'Academic offerings', 'UNKNOWN', 'A complete permission-scoped semester inventory is unavailable.'))
    checks.push(result('STAFF', 'Instructor coverage', 'UNKNOWN', 'Teaching-assignment coverage cannot be assessed.'))
    checks.push(result('CAPACITY', 'Enrollment capacity', 'UNKNOWN', 'Capacity and waitlist inventory is unavailable.'))
    checks.push(result('SCHEDULE', 'Timetable', 'UNKNOWN', 'Stored timetable metadata is unavailable.'))
  } else {
    const open = offerings.filter(r => r?.offering_status === 'OPEN')
    const noInstructor = open.filter(r => !Array.isArray(r.instructor_ids) || r.instructor_ids.length === 0).length
    const oversubscribed = offerings.filter(r => {
      const cap = safeCount(r?.capacity), enrolled = safeCount(r?.enrolled_count)
      return cap !== null && enrolled !== null && enrolled > cap
    }).length
    const unknownCapacity = offerings.filter(r => safeCount(r?.capacity) === null || safeCount(r?.enrolled_count) === null).length
    const withoutSlot = open.filter(r => !String(r?.slot_day || '').trim() || !String(r?.start_time || '').trim() || !String(r?.end_time || '').trim()).length
    const conflicts = findings.filter(r => /conflict|clash|overlap/i.test(String(r?.kind || ''))).length
    checks.push(result('COURSES', 'Academic offerings', offerings.length ? 'PASS' : 'REVIEW',
      'Presence of offerings is not proof of complete course setup.', offerings.length))
    checks.push(result('STAFF', 'Instructor coverage', noInstructor ? 'ACTION' : 'PASS',
      'Open offerings with no assigned instructor.', noInstructor))
    checks.push(result('CAPACITY', 'Enrollment capacity', unknownCapacity ? 'UNKNOWN' : oversubscribed ? 'ACTION' : 'PASS',
      'Over-capacity offerings; unknown counts are not treated as zero.', oversubscribed))
    checks.push(result('SCHEDULE', 'Stored timetable', (withoutSlot || conflicts) ? 'ACTION' : 'PASS',
      'Open offerings missing a weekly slot, plus detected collisions. Room and individual student conflicts are not checked.', withoutSlot + conflicts))
  }
  const external = [
    { code:'BACKUP', label:'Verified database backup AND test restore', status:'NOT_VERIFIED' },
    { code:'JUDGE', label:'Live Docker grading and hidden-test isolation', status:'NOT_VERIFIED' },
    { code:'LOAD', label:'Concurrent student traffic and performance', status:'NOT_VERIFIED' },
    { code:'ACCESS', label:'Accessibility and multi-device acceptance', status:'NOT_VERIFIED' },
    { code:'DISASTER', label:'Disaster recovery, monitoring and rollback', status:'NOT_VERIFIED' },
    { code:'INTEGRATIONS', label:'Institutional SSO and SIS integration', status:'NOT_VERIFIED' },
  ]
  const review = checks.some(c => c.status !== 'PASS')
  return { checks, external, status: review ? 'REVIEW_REQUIRED' : 'AUTOMATED_CHECKS_PASSED',
    statement: 'Automated metadata checks are NOT a production-readiness certificate. External gates remain unverified.',
    checkedAt: new Date().toISOString() }
}

/** CSV injection protection for values copied into an admin-local review file. */
export function safeReadinessCsvCell(value) {
  const raw = String(value ?? '').replace(/\r|\n/g, ' ').slice(0, 500)
  const guarded = /^[\s]*[=+\-@\t]/.test(raw) ? "'" + raw : raw
  return '"' + guarded.replace(/"/g, '""') + '"'
}
export function readinessCsv(report) {
  const rows = [['code','check','status','count','detail']]
  for (const c of [...(report?.checks || []), ...(report?.external || [])]) {
    rows.push([c.code, c.label, c.status, c.count ?? '', c.detail || 'Externally verified evidence required'])
  }
  return '\uFEFF' + rows.map(r=>r.map(safeReadinessCsvCell).join(',')).join('\r\n')+'\r\n'
}
