/** Authorized visibility flags only: no raw marks or protected answer content is read. */
export function summarizeStudentQuizActivity(attempts,appeals){
 const items=Array.isArray(attempts)?attempts:[];const reviews=Array.isArray(appeals)?appeals:[]
 return {submitted:items.length,marksVisible:items.filter(a=>a.marks_visible===true).length,reviewAvailable:items.filter(a=>a.answer_review_visible===true).length,appealsOpen:reviews.filter(a=>['OPEN','PENDING','IN_REVIEW'].includes(String(a.appeal_status||'').toUpperCase())).length}
}
