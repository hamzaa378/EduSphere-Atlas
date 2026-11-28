/** Bounded pagination for already authorized search results; no browser persistence. */
export function pageAuthorizedResults(rows, page=1, size=25){
 const safe=Array.isArray(rows)?rows.slice(0,500):[]
 const n=Number.isSafeInteger(size)?Math.max(1,Math.min(size,50)):25
 const totalPages=Math.max(1,Math.ceil(safe.length/n))
 const current=Number.isSafeInteger(page)?Math.max(1,Math.min(page,totalPages)):1
 return {items:safe.slice((current-1)*n,current*n),total:safe.length,page:current,totalPages}
}
