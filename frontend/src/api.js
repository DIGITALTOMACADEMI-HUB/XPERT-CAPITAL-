let csrf = ''
export const setCsrf = (v) => { csrf = v || csrf }

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch('/api' + path, {
    method,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  let data = {}
  try { data = await res.json() } catch { /* réponse vide */ }
  if (!res.ok) {
    const e = new Error(data.error || 'server_error')
    e.code = data.error || 'server_error'
    e.status = res.status
    throw e
  }
  return data
}
