// Browser-only preferences and export helpers. Never store academic answers or credentials here.
export function getStudioPreference(key, fallback) {
  try { return localStorage.getItem(`edusphere:display:${key}`) || fallback } catch { return fallback }
}
export function setStudioPreference(key, value) {
  try { localStorage.setItem(`edusphere:display:${key}`, String(value)); return true } catch { return false }
}
const escapeIcs = value => String(value ?? '').replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
function utcValue(date) { return date.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z') }
export function workloadByDay(events, start = new Date(), count = 7, timezone = undefined) {
  if(!Number.isFinite(start.getTime())||!Number.isInteger(count)||count<1||count>90)return []
  const formatter=new Intl.DateTimeFormat('en-CA',{timeZone:timezone,year:'numeric',month:'2-digit',day:'2-digit'})
  const dayKey=date=>{const p=formatter.formatToParts(date);return ['year','month','day'].map(t=>p.find(x=>x.type===t).value).join('-')}
  const from=new Date(`${dayKey(start)}T12:00:00Z`)
  const weekday=new Intl.DateTimeFormat('en',{timeZone:'UTC',weekday:'short'})
  const keys=Array.from({length:count},(_,i)=>{const d=new Date(from);d.setUTCDate(d.getUTCDate()+i);return {key:d.toISOString().slice(0,10),label:weekday.format(d),count:0}})
  const match=new Map(keys.map(d=>[d.key,d]))
  for(const event of events){const d=new Date(event.at);if(!Number.isFinite(d.getTime()))continue;const key=event.all_day?String(event.at).slice(0,10):dayKey(d);const row=match.get(key);if(row)row.count++}
  return keys
}
export function buildIcs(events, name = 'EduSphere deadlines', options = {}) {
  // VALARM is handled by imported calendar clients even when EduSphere is closed.
  // It does not schedule background work in the EduSphere browser tab.
  const alarms = options.reminders === true ? [1440, 60] : []
  const now = utcValue(new Date()), lines = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//EduSphere//Learning Calendar//EN','CALSCALE:GREGORIAN',`X-WR-CALNAME:${escapeIcs(name)}`]
  for (const event of events) {
    const at = new Date(event.at); if (!Number.isFinite(at.getTime())) continue
    const end = new Date(at.getTime() + 30 * 60_000)
    const uid = encodeURIComponent(String(event.id || `${event.kind}-${event.name}-${utcValue(at)}`))
    // Keep date-only exams on the institution's source date, even if the
    // exporting browser is in a different timezone.
    const originalDay = String(event.at || '').slice(0,10)
    const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(originalDay) ? originalDay.replace(/-/g,'') : utcValue(at).slice(0,8)
    const nextDay = new Date(`${originalDay}T12:00:00Z`)
    if(Number.isFinite(nextDay.getTime()))nextDay.setUTCDate(nextDay.getUTCDate()+1)
    const dateEnd = Number.isFinite(nextDay.getTime()) ? nextDay.toISOString().slice(0,10).replace(/-/g,'') : dateOnly
    const timeFields = event.all_day
      ? [`DTSTART;VALUE=DATE:${dateOnly}`, `DTEND;VALUE=DATE:${dateEnd}`]
      : [`DTSTART:${utcValue(at)}`, `DTEND:${utcValue(end)}`]
    lines.push('BEGIN:VEVENT', `UID:edusphere-${uid}@local`, `DTSTAMP:${now}`, ...timeFields,
      `SUMMARY:${escapeIcs(event.kind || 'Activity')} - ${escapeIcs(event.name || 'Untitled')}`,
      `DESCRIPTION:${escapeIcs(event.course || 'EduSphere')}`)
    for (const minutes of alarms) {
      lines.push('BEGIN:VALARM', 'ACTION:DISPLAY',
        `DESCRIPTION:${escapeIcs('EduSphere deadline: ' + (event.name || 'Activity'))}`,
        `TRIGGER:-PT${minutes}M`, 'END:VALARM')
    }
    lines.push('END:VEVENT')
  }
  lines.push('END:VCALENDAR')
  return `${lines.join('\r\n')}\r\n`
}
