/** Resolve ONLY paths under the configured EduSphere API root.
 * An absolute URL, scheme-relative URL, backslash or traversal could send
 * the Authorization bearer token to a different server. Fail closed.
 */
export function trustedApiUrl(base, path) {
  if (typeof base !== 'string' || !base || typeof path !== 'string' ||
      !path.startsWith('/') || path.startsWith('//') ||
      /[\\\u0000-\u001f\u007f]/.test(path) ||
      /(?:^|\/)(?:\.|%2e){1,2}(?:\/|$)/i.test(path)) {
    throw new TypeError('Authenticated API requests require a local API path.')
  }
  return `${base.replace(/\/$/, '')}${path}`
}
