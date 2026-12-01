import { academicId, assessmentLink } from './lmsNavigation.js'
const clean = v => String(v ?? '').trim().toLowerCase()
export function filterActivities(rows,{kind='ALL',query='',format='ALL',titleKey='assignment_title'}={}){
 const q=clean(query)
 return (Array.isArray(rows)?rows:[]).filter(r=>{
  if(kind==='PRACTICE'&&r.is_practice!=='Y')return false
  if(kind==='GRADED'&&r.is_practice!=='N')return false
  if(format!=='ALL'){
   const type=r.web_project_mode==='Y'?'WEB_PROJECT':r.submission_mode==='CODE_ONLY'?'CODE_ONLY':'ANY'
   if(type!==format)return false
  }
  return !q||clean(r[titleKey]).includes(q)
 })
}
export function filterMaterials(rows,{query='',type='ALL'}={}){
 return (Array.isArray(rows)?rows:[]).filter(r=>(type==='ALL'||r.material_type===type)&&clean(r.material_title).includes(clean(query)))
}
export function assignmentReviewLink(offeringId,assignmentId){
 if(!academicId(offeringId)||!academicId(assignmentId))return null
 return assessmentLink(offeringId,assignmentId,'ASSIGNMENT','INSTRUCTOR')
}
