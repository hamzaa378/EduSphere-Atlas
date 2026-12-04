import { request,unwrap,requestBlob } from './http.js'
const root='/teaching/v1/'
const id=v=>{const n=Number(v);if(!Number.isSafeInteger(n)||n<1||n>2147483647)throw Error('Choose a valid course.');return n}
const offer=(v,s)=>`offerings/${id(v)}/${s}/`
const get=p=>request(root+p).then(unwrap)
const send=(p,method,data)=>request(root+p,{method,body:JSON.stringify(data)}).then(unwrap)
export const teaching={
 capabilities:()=>get('capabilities/'),
 overview:v=>get('overview/'+(v?'?offering_id='+id(v):'')),
 archive:v=>get(offer(v,'archive-preview')),
 bulk:(v,data)=>send(offer(v,'bulk-schedule'),'POST',data),
 library:v=>get(offer(v,'library')),
 save:(v,data)=>send(offer(v,'library'),'POST',data),
 snapshot:(v,data)=>send(offer(v,'library/snapshot'),'POST',data),
 support:v=>get(offer(v,'support')),
 saveSupport:(v,data)=>send(offer(v,'support'),'PUT',data),
 assistant:v=>get(offer(v,'assistant')),
 calendar:v=>requestBlob(root+'calendar/'+(v?'?offering_id='+id(v):'')),
 cartridge:v=>requestBlob(root+offer(v,'cartridge')),
 cartridgePreview:form=>request(root+'cartridge/preview/',{method:'POST',body:form}).then(unwrap),
 qtiExport:qid=>send('qti/export/','POST',{question_ids:[id(qid)],confirm:true}),
 qtiPreview:xml=>send('qti/preview/','POST',{xml}),
 sso:()=>get('sso-readiness/'),
}
