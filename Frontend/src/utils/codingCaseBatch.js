// Local authoring only. The server validates the saved config again.
import { outputMatches } from './outputComparison.js'
const modes = new Set(['exact','tokens','unordered_tokens','numeric'])
const allowedKeys = new Set(['input','expected_output','weight','hidden','accepted_outputs','comparison','absolute_tolerance','relative_tolerance'])
const textLength = s => [...s].length
function validText(s, max) {
  if (typeof s !== 'string' || textLength(s) > max) return false
  // Reject unpaired UTF-16 surrogates rather than silently replacing them.
  return ![...s].some(c => c.length === 1 && /[\uD800-\uDFFF]/.test(c))
}
export function normalizeCaseBatch(rows) {
  if (!Array.isArray(rows) || rows.length < 1 || rows.length > 20) throw new Error('Provide 1–20 test cases.')
  const cases = rows.map((row,i) => {
    const fail = message => { throw new Error(`Case ${i+1}: ${message}`) }
    if (!row || typeof row !== 'object' || Array.isArray(row) || Object.keys(row).some(k=>!allowedKeys.has(k))) fail('Unknown or invalid case fields.')
    if (!validText(row.input,4096) || new TextEncoder().encode(row.input).length > 4096 || !validText(row.expected_output,8192)) fail('Input must be valid UTF-8 text within 4096 bytes; expected output must be within 8192 characters.')
    const weight = row.weight === undefined ? 1 : row.weight, hidden = row.hidden === undefined ? true : row.hidden
    if (!Number.isInteger(weight) || weight < 1 || weight > 100) fail('Weight must be an integer from 1 to 100.')
    if (typeof hidden !== 'boolean') fail('Hidden must be a boolean.')
    const alternatives = row.accepted_outputs === undefined ? [] : row.accepted_outputs
    if (!Array.isArray(alternatives) || alternatives.length > 8 || alternatives.some(s=>!validText(s,8192))) fail('Provide at most eight valid alternative outputs.')
    const mode = row.comparison === undefined ? 'exact' : row.comparison
    if (!modes.has(mode)) fail('Invalid comparison mode.')
    const result = {input:row.input,expected_output:row.expected_output,weight,hidden}
    if (alternatives.length) result.accepted_outputs = [...alternatives]
    if (mode !== 'exact') result.comparison = mode
    for (const key of ['absolute_tolerance','relative_tolerance']) {
      if (mode !== 'numeric') {if (key in row) fail('Tolerance is only valid in numeric mode.');continue}
      const value = row[key] === undefined ? 1e-6 : row[key]
      if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > .1 || (value !== 0 && value < 1e-12)) fail('Invalid numeric tolerance.')
      result[key] = value
    }
    if (mode === 'numeric' && [row.expected_output,...alternatives].some(expected=>!outputMatches(expected,{...result,expected_output:expected,accepted_outputs:[]}))) fail('Numeric comparison requires finite decimal output tokens.')
    return result
  })
  // Case-only budget: the full configuration (including languages) is checked server-side.
  if (new TextEncoder().encode(JSON.stringify(cases)).length > 128000) throw new Error('Case batch exceeds 128 KB.')
  return cases
}
export function parseCaseBatch(text) {
  if (typeof text !== 'string' || new TextEncoder().encode(text).length > 256000) throw new Error('JSON import exceeds 256 KB.')
  let value
  try {value=JSON.parse(text.replace(/^\uFEFF/,''))} catch {throw new Error('Invalid JSON. Paste an array of test cases.')}
  return normalizeCaseBatch(value)
}
export function caseBatchSummary(rows) {
  const cases=normalizeCaseBatch(rows), seen=new Set(), repeated=[]
  let publicWeight=0,hiddenWeight=0
  cases.forEach((c,i)=>{if(seen.has(c.input)) repeated.push(i+1);seen.add(c.input);if(c.hidden)hiddenWeight+=c.weight;else publicWeight+=c.weight})
  return {count:cases.length,publicCount:cases.filter(c=>!c.hidden).length,hiddenCount:cases.filter(c=>c.hidden).length,publicWeight,hiddenWeight,totalWeight:publicWeight+hiddenWeight,repeated}
}
export function codingDraftSignature(languages,rows) {
  try {return JSON.stringify({languages:[...languages].sort(),tests:normalizeCaseBatch(rows)})} catch {return null}
}
