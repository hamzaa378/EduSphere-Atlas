// Dates are schedule indicators, never a declaration of overdue academic work.
export const progressLabel = Object.freeze({SUBMISSION_RECORDED:'Submission recorded',STARTED_OR_DRAFT:'Started or draft recorded',NO_SUBMISSION_RECORDED:'No submission recorded',SCHEDULE_ONLY:'Schedule only',UNKNOWN:'Progress unavailable'})
export function taskTiming(event, now=Date.now(), timezone='UTC') {
  const at=Date.parse(event.at)
  if(!Number.isFinite(at)||!Number.isFinite(now))return 'UNKNOWN'
  if(event.all_day){
    let day
    try{const p=new Intl.DateTimeFormat('en-CA',{timeZone:timezone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(now));day=['year','month','day'].map(t=>p.find(x=>x.type===t).value).join('-')}catch{return 'UNKNOWN'}
    const date=String(event.at).slice(0,10)
    return date<day?'PAST':date===day?'TODAY':'UPCOMING'
  }
  return at<now?'PAST':at-now<=86400000?'TODAY':'UPCOMING'
}
export function taskRows(items, {kind='ALL',progress='ALL',timing='ALL',search='',now=Date.now(),timezone='UTC'}={}){
  const needle=String(search).trim().toLowerCase()
  return (Array.isArray(items)?items:[]).map(e=>({...e,timing:taskTiming(e,now,timezone)})).filter(e=>
    (kind==='ALL'||(kind==='QUIZ'?e.kind.startsWith('QUIZ'):e.kind===kind)) &&
    (progress==='ALL'||e.progress===progress) && (timing==='ALL'||e.timing===timing) &&
    `${e.name} ${e.course}`.toLowerCase().includes(needle))
}
