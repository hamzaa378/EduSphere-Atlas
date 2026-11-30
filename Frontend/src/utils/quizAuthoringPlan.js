export function buildAttachmentPlan(ids, start, uniform, individual, overrides={}) {
  if(!Array.isArray(ids)||ids.length<1||ids.length>50||new Set(ids.map(Number)).size!==ids.length)throw Error('Choose 1–50 unique questions.')
  const order=Number(start)
  if(!Number.isSafeInteger(order)||order<1||order+ids.length-1>99999)throw Error('Enter a valid starting order.')
  let totalCents=0
  const items=ids.map(raw=>{
    const id=Number(raw),value=individual?(overrides[String(id)]??uniform):uniform
    const marks=Number(value),cents=Math.round(marks*100)
    if(!Number.isSafeInteger(id)||id<1||id>2147483647||value===''||value===null||!Number.isFinite(marks)||marks<=0||marks>1000||Math.abs(marks*100-cents)>1e-8||cents<1)throw Error('Each question needs valid positive marks with at most two decimal places.')
    totalCents+=cents
    return {question_id:id,question_marks:marks}
  })
  return {payload:individual?{items,start_order:order}:{question_ids:items.map(i=>i.question_id),start_order:order,question_marks:items[0].question_marks},total:totalCents/100}
}
