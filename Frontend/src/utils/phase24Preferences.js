// Private, browser-local display preferences. No roles, grades, or other sensitive data.
// Keys include account name; values are clamped and never sent to an API.
const PREFIX = 'edusphere:display:v2:'
const THEMES = new Set(['light','dark'])
const SCALES = new Set(['normal','large','extra'])
const DENSITIES = new Set(['comfortable','compact'])
export const prefKey = name => PREFIX + encodeURIComponent(String(name||'guest').trim().toLowerCase()).slice(0,180)
export function normalizePreferences(value={}) {
  return {theme:THEMES.has(value?.theme)?value.theme:'light',density:DENSITIES.has(value?.density)?value.density:'comfortable',textScale:SCALES.has(value?.textScale)?value.textScale:'normal',reduceMotion:value?.reduceMotion===true}
}
export function loadPreferences(name, storage=globalThis.localStorage) {
  try {const raw=storage?.getItem(prefKey(name));return normalizePreferences(raw && raw.length<=2000?JSON.parse(raw):{})}
  catch{return normalizePreferences()}
}
export function savePreferences(name,change, storage=globalThis.localStorage){
 const next=normalizePreferences({...loadPreferences(name,storage),...change})
 try {storage?.setItem(prefKey(name),JSON.stringify(next));return next} catch{return next}
}
export function applyPreferences(root,prefs){
 if(!root)return
 const p=normalizePreferences(prefs)
 root.dataset.edusphereTheme=p.theme
 root.dataset.edusphereDensity=p.density
 root.dataset.edusphereText=p.textScale
 root.dataset.edusphereMotion=p.reduceMotion?'reduced':'normal'
}
