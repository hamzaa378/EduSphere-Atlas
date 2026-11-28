/** Read-only scenario calculations; no marks or hidden answers are persisted or fetched. */
export function scenarioProjection(components, overrides = {}) {
  let weighted = 0, coveredWeight = 0, configuredWeight = 0
  for (const c of components || []) {
    const max = Number(c.max_marks), weight = Number(c.weight_percentage)
    if (!Number.isFinite(max) || max <= 0 || !Number.isFinite(weight) || weight < 0) continue
    configuredWeight += weight
    const key = String(c.component_id)
    const manual = Object.prototype.hasOwnProperty.call(overrides, key) ? overrides[key] : undefined
    const visible = c.mark_status === 'RECORDED' && c.marks_obtained !== null && c.marks_obtained !== undefined
    let score = null
    if (manual !== undefined && manual !== '') score = Number(manual)
    else if (manual === undefined && visible) score = Number(c.marks_obtained)
    if (score === null || !Number.isFinite(score) || score < 0 || score > max) continue
    weighted += (score / max) * weight
    coveredWeight += weight
  }
  return { weighted: Math.round(weighted * 100) / 100,
    coveredWeight: Math.round(coveredWeight * 100) / 100,
    configuredWeight: Math.round(configuredWeight * 100) / 100,
    fullyProjected: configuredWeight > 0 && coveredWeight >= configuredWeight - 0.001 }
}
