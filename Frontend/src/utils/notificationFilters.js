/** Filters only notifications already returned for the logged-in user. */
export function notificationKinds(items) {
  return [...new Set((Array.isArray(items) ? items : []).map(x => String(x.notice_type || '').toUpperCase()).filter(Boolean))].sort()
}
export function filterNotifications(items, { query = '', kind = 'ALL', unreadOnly = false } = {}) {
  const term = String(query || '').trim().toLocaleLowerCase().slice(0, 160)
  const category = String(kind || 'ALL').toUpperCase()
  return (Array.isArray(items) ? items : []).filter(item => {
    if (unreadOnly && item.is_read !== 'N') return false
    if (category !== 'ALL' && String(item.notice_type || '').toUpperCase() !== category) return false
    if (!term) return true
    return [item.title,item.body,item.notice_type].some(value => String(value || '').toLocaleLowerCase().includes(term))
  })
}
