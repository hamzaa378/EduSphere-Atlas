// Presentation-only: never grants or revokes permissions.
const EXTRA = new Set(['/web-studio','/drafts','/student/focus','/student/recovery',
  '/instructor/assessment-planner','/admin/operations','/admin/readiness',
  '/admin/semester-planner','/academic-suite'])
const key = (name,role) => 'edusphere:nav:v1:'+encodeURIComponent(JSON.stringify([String(name||'guest'),String(role||'')]))
export function loadNavigationProfile(name,role,storage=globalThis.localStorage){
  try{return storage?.getItem(key(name,role))==='all'?'all':'core'}catch{return 'core'}
}
export function saveNavigationProfile(name,role,profile,storage=globalThis.localStorage){
  const value=profile==='all'?'all':'core'
  try{storage?.setItem(key(name,role),value)}catch{/* private browsing */}
  return value
}
export function visibleNavigation(links,{profile='core',query='',path=''}={}){
  const search=String(query).trim().toLowerCase()
  return links.filter(link=>{
    if(search)return `${link.label} ${link.group}`.toLowerCase().includes(search)
    const active=path===link.to||path.startsWith(link.to+'/')
    return profile==='all'||!EXTRA.has(link.to)||active
  })
}
