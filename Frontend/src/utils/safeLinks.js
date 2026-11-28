/** Allow external student uploads/material links only over HTTP(S). */
export function safeExternalUrl(value) {
  if (typeof value !== 'string' || !value.trim() || value.length > 500 || /[\\\x00-\x1f]/.test(value)) return null
  try {
    const url = new URL(value.trim())
    if (!['http:', 'https:'].includes(url.protocol) || !url.hostname || url.username || url.password) return null
    return url.href
  } catch { return null }
}
