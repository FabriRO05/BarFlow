export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function request(path, { method = 'GET', data, csrf, signal, idempotencyKey, download } = {}) {
  const headers = { Accept: 'application/json' }
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  if (csrf !== undefined) headers['X-CSRF-Token'] = csrf
  if (idempotencyKey !== undefined) headers['Idempotency-Key'] = idempotencyKey
  if (download) headers.Accept = download
  const response = await fetch('/api' + path, {
    method, headers, signal, credentials: 'same-origin',
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (response.status === 204) return
  if (download && response.ok) return response.blob()
  const result = await response.json().catch(() => null)
  if (!response.ok || result === null) {
    throw new ApiError(response.status, result?.error ?? 'No se pudo completar la solicitud.')
  }
  return result
}

async function mutate(path, data, signal, method = 'POST', idempotencyKey) {
  const { csrfToken } = await request('/csrf', { signal })
  return request(path, { method, data, csrf: csrfToken, signal, idempotencyKey })
}

const invitationsPath = (local) => '/locals/' + encodeURIComponent(local) + '/invitations'

export const api = {
  session: (signal) => request('/auth/session', { signal }),
  register: (data) => mutate('/auth/register', data),
  login: (data) => mutate('/auth/login', data),
  logout: () => mutate('/auth/logout'),
  locals: (signal) => request('/locals', { signal }),
  local: (id) => request('/locals/' + encodeURIComponent(id)),
  createLocal: (data) => mutate('/locals', data),
  invitations: (id, signal) => request(invitationsPath(id), { signal }),
  issueInvitation: (id) => mutate(invitationsPath(id)),
  revokeInvitation: (id, invitation) => mutate(invitationsPath(id) + '/' + encodeURIComponent(invitation) + '/revoke'),
  previewInvitation: (token, signal) => mutate('/invitations/preview', { token }, signal),
  acceptInvitation: (token, signal) => mutate('/invitations/accept', { token }, signal),
}

export function errorMessage(error) {
  return error instanceof ApiError ? error.message : 'No se pudo conectar con BarFlow. Volvé a intentar.'
}

export function localOperations(id) {
  const base = '/locals/' + encodeURIComponent(id)
  return {
    catalog: (signal) => request(base + '/catalog', { signal }),
    importCatalog: () => mutate(base + '/catalog/import'),
    read: (path, signal) => request(base + path, { signal }),
    write: (path, data, method, key) => mutate(base + path, data, undefined, method, key),
    download: async (path, filename, contentType = 'text/csv') => {
      const file = await request(base + path, { download: contentType })
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.append(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 0)
    },
    save: (collection, data, rowId) => {
      const path = base + '/' + collection + (rowId ? '/' + encodeURIComponent(rowId) : '')
      return mutate(path, data, undefined, rowId ? 'PUT' : 'POST')
    },
  }
}
