// Web assignments are stored as versioned TEXT inside Oracle; not auto-graded.
export const WEB_ASSIGNMENT_MARKER='EDUSPHERE_WEB_PROJECT_V1\n'
const enc=new TextEncoder()
export function encodeWebAssignment(code){
  if(!code||typeof code!=='object'||Array.isArray(code)||Object.keys(code).sort().join(',')!=='css,html,js')throw new Error('Provide exactly HTML, CSS and JavaScript files.')
  if(Object.values(code).some(s=>typeof s!=='string'||s.length>40000)||!code.html.trim())throw new Error('A web project needs valid HTML source.')
  const text=WEB_ASSIGNMENT_MARKER+JSON.stringify(code)
  if(enc.encode(text).length>40000)throw new Error('Web project exceeds 40 KB total.')
  return text
}
export function decodeWebAssignment(text){
  if(typeof text!=='string'||!text.startsWith(WEB_ASSIGNMENT_MARKER)||enc.encode(text).length>40000)return null
  try{
    const data=JSON.parse(text.slice(WEB_ASSIGNMENT_MARKER.length))
    encodeWebAssignment(data)
    return data
  }catch{return null}
}
