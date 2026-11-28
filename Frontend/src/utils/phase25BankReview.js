// Instructor-visible question metadata only. Advisory, NOT authoritative
// assessment-readiness or evidence of grading validity.
export function reviewQuestion(q){
 const reasons=[],text=String(q?.question_text||'').trim(),type=String(q?.question_type||'')
 if(!text)reasons.push('Missing question text')
 else if(text.length<20)reasons.push('Very short question statement')
 if(!String(q?.topic_tag||'').trim())reasons.push('No academic topic')
 if(['MCQ_SINGLE','MCQ_MULTI'].includes(type) && q?.option_count!=null && Number.isFinite(Number(q.option_count)) && Number(q.option_count)<2)reasons.push('Fewer than two answer choices listed')
 return reasons
}
export function bankReviewSummary(questions){
 const rows=Array.isArray(questions)?questions:[]
 const flagged=rows.map(q=>({question_id:q.question_id,reasons:reviewQuestion(q)})).filter(q=>q.reasons.length)
 return {total:rows.length,flagged:flagged.length,untagged:flagged.filter(f=>f.reasons.includes('No academic topic')).length,items:flagged}
}
export function visibleBankSelection(questions,existing=[],limit=50){
 const picked=[...new Set((Array.isArray(existing)?existing:[]).map(String))]
 const available=(Array.isArray(questions)?questions:[]).map(q=>String(q.question_id)).filter(x=>/^\d+$/.test(x))
 return [...new Set([...picked,...available])].slice(0,limit)
}
