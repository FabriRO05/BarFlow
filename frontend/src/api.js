export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function request(path, { method = 'GET', data, csrf, signal } = {}) {
  const headers = { Accept: 'application/json' }
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  if (csrf !== undefined) headers['X-CSRF-Token'] = csrf
  const response = await fetch('/api' + path, {
    method, headers, signal, credentials: 'same-origin',
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (response.status === 204) return
  const result = await response.json().catch(() => null)
  if (!response.ok || result === null) {
    throw new ApiError(response.status, result?.error ?? 'No se pudo completar la solicitud.')
  }
  return result
}

async function mutate(path, data) {
  const { csrfToken } = await request('/csrf')
  return request(path, { method: 'POST', data, csrf: csrfToken })
}

export const api = {
  session: (signal) => request('/auth/session', { signal }),
  register: (data) => mutate('/auth/register', data),
  login: (data) => mutate('/auth/login', data),
  logout: () => mutate('/auth/logout'),
  locals: (signal) => request('/locals', { signal }),
  local: (id) => request('/locals/' + encodeURIComponent(id)),
  createLocal: (data) => mutate('/locals', data),
}

export function errorMessage(error) {
  return error instanceof ApiError ? error.message : 'No se pudo conectar con BarFlow. Volvé a intentar.'
}
