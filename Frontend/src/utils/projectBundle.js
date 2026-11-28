export const PROJECT_MARKER = 'EDUSPHERE_PROJECT_V1\n'
const extensions = {
  python:['.py'],javascript:['.js'],typescript:['.ts'],c:['.c','.h'],cpp:['.cpp','.hpp','.h'],
  java:['.java'],go:['.go'],ruby:['.rb'],php:['.php'],perl:['.pl','.pm'],
}
const mainNames = {python:'main.py',javascript:'main.js',typescript:'main.ts',c:'main.c',cpp:'main.cpp',
  java:'Main.java',go:'main.go',ruby:'main.rb',php:'main.php',perl:'main.pl'}
const size = text => new TextEncoder().encode(text).length
export function encodeProject(language, main, filesText='{}') {
  if (typeof main !== 'string' || !extensions[language]) throw new Error('Select a supported language.')
  let files
  try { files = JSON.parse(filesText || '{}') } catch { throw new Error('Helper files must be valid JSON.') }
  if (!files || Array.isArray(files) || typeof files !== 'object') throw new Error('Helper files must be a JSON object.')
  const entries = Object.entries(files)
  if (entries.length > 5) throw new Error('At most five helper files are supported.')
  const seen = new Set([mainNames[language].toLowerCase()])
  for (const [name, source] of entries) {
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,38}\.[A-Za-z0-9]{1,4}$/.test(name) ||
        !extensions[language].some(ext=>name.endsWith(ext)) || seen.has(name.toLowerCase()))
      throw new Error(`Invalid helper filename: ${name}`)
    if (typeof source !== 'string' || size(source)>12000) throw new Error('Each helper source must be 12 KB or less.')
    seen.add(name.toLowerCase())
  }
  if (size(main)+entries.reduce((n,[,src])=>n+size(src),0)>40000) throw new Error('Combined code exceeds 40 KB.')
  if (!entries.length) return main
  const packed=PROJECT_MARKER+JSON.stringify({main,files:Object.fromEntries(entries.sort(([a],[b])=>a.localeCompare(b)))})
  if (size(packed)>40000) throw new Error('Source and project metadata exceed 40 KB.')
  return packed
}
export function decodeProject(code) {
  if (typeof code!=='string' || !code.startsWith(PROJECT_MARKER)) return {main:code||'',filesText:'{}'}
  try {
    const obj=JSON.parse(code.slice(PROJECT_MARKER.length))
    if (typeof obj.main!=='string' || !obj.files || typeof obj.files!=='object') throw new Error('Invalid project')
    return {main:obj.main,filesText:JSON.stringify(obj.files,null,2)}
  } catch { return {main:'',filesText:'{}'} }
}
