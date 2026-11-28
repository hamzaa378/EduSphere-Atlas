// Pure UI state helpers. Server authorization and revision checks remain authoritative.
export function evidenceActions(report,role){
 const rows=Array.isArray(report?.items)?report.items:[]
 const latest=rows.at(-1)
 const open=report?.project_status==='ACTIVE'&&['PENDING','REVISION_REQUIRED'].includes(report?.milestone_status)
 return {submit:Boolean(open&&role==='STUDENT'&&(!latest||latest.status==='REVISION_REQUIRED')&&rows.length<report.max_versions),review:Boolean(open&&['ADMIN','INSTRUCTOR'].includes(role)&&latest?.status==='SUBMITTED')}
}
export function evidenceBytes(value){return new TextEncoder().encode(String(value).trim()).length}
export function bookmarkFilter(enabled,savedOnly){return enabled&&savedOnly?{saved_only:'1'}:{}}
