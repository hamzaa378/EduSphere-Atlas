/** Pure community discovery helpers; only filter content authorized by the API. */
export function filterTopics(topics, { query = '', kind = 'ALL', status = 'ALL', order = 'newest' } = {}) {
  const text = String(query).trim().toLocaleLowerCase().slice(0,160)
  const allowedKind = ['ALL','DISCUSSION','QNA'].includes(kind) ? kind : 'ALL'
  const allowedStatus = ['ALL','OPEN','RESOLVED','LOCKED'].includes(status) ? status : 'ALL'
  return (Array.isArray(topics) ? topics : [])
    .filter(p => !p.parent_post_id)
    .filter(p => allowedKind === 'ALL' || p.post_kind === allowedKind)
    .filter(p => allowedStatus === 'ALL' || p.post_status === allowedStatus)
    .filter(p => !text || [p.title,p.body,p.author_name].some(v => String(v||'').toLocaleLowerCase().includes(text)))
    .sort((a,b) => order === 'oldest' ? Number(a.post_id)-Number(b.post_id) : Number(b.post_id)-Number(a.post_id))
}
export function filterStudy(items, query = '', kind = 'ALL') {
  const text=String(query).trim().toLocaleLowerCase().slice(0,160)
  return (Array.isArray(items)?items:[]).filter(i => (kind==='ALL'||i.item_kind===kind) &&
    (!text||[i.title,i.body].some(v=>String(v||'').toLocaleLowerCase().includes(text))))
}
export function filterTeams(teams, query = '', status = 'ALL') {
  const text=String(query).trim().toLocaleLowerCase().slice(0,160)
  return (Array.isArray(teams)?teams:[]).filter(t => (status==='ALL'||t.team_status===status) &&
    (!text||String(t.team_name||'').toLocaleLowerCase().includes(text)))
}
