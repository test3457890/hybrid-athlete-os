// The web build uses a same-origin /api proxy. Native WebViews need a reachable HTTPS API.
export function apiUrl(path, { native = false, base = '' } = {}) {
  if (typeof path !== 'string' || !path.startsWith('/api/') || path.startsWith('//')) {
    throw new Error('Invalid API path')
  }
  if (!base) {
    if (native) throw new Error('This mobile build needs an HTTPS API address. See the native setup instructions.')
    return path
  }
  let url
  try { url = new URL(base) } catch { throw new Error('API address must be a valid HTTPS origin') }
  if (url.protocol !== 'https:' || url.username || url.password || url.pathname !== '/' ||
      url.search || url.hash) throw new Error('API address must be an HTTPS origin without a path')
  return url.origin + path
}
