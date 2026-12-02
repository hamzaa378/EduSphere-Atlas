// Only explicitly visible, changed feedback is sent; marks stay in the row workflow.
export function feedbackChanges(rows, assignmentId) {
 const seen=new Set(), result=[]
 for(const row of rows){
  if(String(row.assignment_id)!==String(assignmentId))throw Error('Submission belongs to a different assignment.')
  const id=Number(row.submission_id)
  if(!Number.isSafeInteger(id)||id<1||seen.has(id))throw Error('Invalid or duplicate submission ID.')
  seen.add(id)
  const feedback=String(row.feedback??'')
  if(feedback===String(row.saved_feedback??''))continue
  if(feedback.length>1000)throw Error('Feedback must be at most 1000 characters.')
  if(!validReviewRevision(row.review_revision))throw Error('Reload the current submission review before saving.')
  result.push({submission_id:id,feedback,review_revision:row.review_revision})
 }
 return result
}
export function nextCriterionId(criteria){
 const ids=new Set(criteria.map(c=>c.id));let i=1
 while(ids.has(`criterion_${i}`))i++
 return `criterion_${i}`
}
function cents(value){
 const raw=String(value??'').trim()
 if(!/^\d+(\.\d{1,2})?$/.test(raw))return null
 const n=Math.round(Number(raw)*100)
 return Number.isSafeInteger(n)&&n>=0&&n<=100000?n:null
}
export function rubricScorePreview(criteria,scores){
 if(!Array.isArray(criteria)||!criteria.length)return {valid:false,total:null}
 let total=0;const seen=new Set()
 for(const c of criteria){
  const max=cents(c.max_points),score=cents(scores?.[c.id])
  if(seen.has(c.id)||max===null||max===0||score===null||score>max)return {valid:false,total:null}
  seen.add(c.id);total+=score
 }
 return {valid:true,total:total/100}
}

export function reusableRubric(source,targetMaximum){
 const criteria=source?.criteria,maximum=cents(targetMaximum)
 if(!Array.isArray(criteria)||criteria.length<1||criteria.length>10||maximum===null||maximum===0)throw Error('A valid source rubric and target maximum are required.')
 const seen=new Set();let total=0
 const result=criteria.map(c=>{
  const points=cents(c.max_points)
  if(typeof c.id!=='string'||!(/^[a-z][a-z0-9_]{0,31}$/.test(c.id))||seen.has(c.id)||typeof c.name!=='string'||!c.name.trim()||c.name.trim().length>80||typeof (c.description??'')!=='string'||(c.description??'').length>300||points===null||points===0)throw Error('Source rubric is invalid.')
  seen.add(c.id);total+=points
  return {id:c.id,name:c.name.trim(),max_points:points/100,description:(c.description??'').trim()}
 })
 if(total!==maximum)throw Error('Source rubric total must equal the target assignment maximum. Choose a matching rubric.')
 return result
}

export const validReviewRevision = value => typeof value==='string' && /^[0-9a-f]{64}$/.test(value)
