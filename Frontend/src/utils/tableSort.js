// Decorate once per row; avoid repeated parsing inside the sort comparator.
export function sortByComputedKey(rows, getKey, direction='asc') {
  const sign=direction==='desc'?-1:1
  return rows.map(row=>({row,key:getKey(row)})).sort((a,b)=>sign*(a.key<b.key?-1:a.key>b.key?1:0)).map(entry=>entry.row)
}
