import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import App from './App.jsx'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  window.history.replaceState(null, '', '/')
  window.localStorage.clear()
})

function response(status, body) {
  return { status, ok: status < 400, json: async () => body }
}

function fill(label, value) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

it('registra, inicia sesión, consulta y crea locales y cierra sesión con CSRF renovado', async () => {
  const user = { id: '1', email: 'ana@example.com' }
  const bar = { id: '2', nombre: 'Bar del puerto', tipo: 'establecimiento', rol: 'encargado' }
  const patio = { id: '3', nombre: 'Patio', tipo: 'privado', rol: 'dueno' }
  const credentials = { email: user.email, password: 'Clave123' }
  let currentToken = 0
  const fetch = vi.fn(async (path, options) => {
    const route = options.method + ' ' + path
    if (options.method === 'POST') {
      expect(options.headers['X-CSRF-Token']).toBe('token-' + currentToken)
      expect(options.credentials).toBe('same-origin')
    }
    switch (route) {
      case 'GET /api/auth/session': return response(401, { error: 'Iniciá sesión' })
      case 'GET /api/csrf': return response(200, { csrfToken: 'token-' + ++currentToken })
      case 'POST /api/auth/register':
        expect(JSON.parse(options.body)).toEqual(credentials)
        return response(202, { message: 'Solicitud recibida.' })
      case 'POST /api/auth/login':
        expect(JSON.parse(options.body)).toEqual(credentials)
        return response(200, { user })
      case 'GET /api/locals': return response(200, { locals: [bar] })
      case 'GET /api/locals/2': return response(200, { local: bar })
      case 'GET /api/locals/2/catalog': return response(200, { bebidas: [], presentaciones: [] })
      case 'GET /api/locals/2/locations': return response(200, { ubicaciones: [] })
      case 'GET /api/locals/2/events': return response(200, { eventos: [] })
      case 'GET /api/locals/2/purchase-lists': return response(200, { listas: [] })
      case 'GET /api/locals/3/catalog': return response(200, { bebidas: [], presentaciones: [] })
      case 'GET /api/locals/3/locations': return response(200, { ubicaciones: [] })
      case 'GET /api/locals/3/events': return response(200, { eventos: [] })
      case 'GET /api/locals/3/purchase-lists': return response(200, { listas: [] })
      case 'POST /api/locals':
        expect(JSON.parse(options.body)).toEqual({ nombre: 'Patio', tipo: 'privado' })
        return response(201, { local: patio })
      case 'GET /api/locals/3/invitations': return response(200, { invitations: [] })
      case 'POST /api/auth/logout': return response(204)
      default: throw new Error('Solicitud inesperada')
    }
  })
  vi.stubGlobal('fetch', fetch)
  render(<App />)

  expect(within(screen.getByRole('main')).getByText('BarFlow')).toBeVisible()
  await screen.findByRole('heading', { name: 'Iniciá sesión' })
  fireEvent.click(screen.getByRole('button', { name: 'Crear una cuenta' }))
  expect(screen.getByText('Usá entre 8 y 128 caracteres.')).toBeVisible()
  fill('Correo electrónico', credentials.email)
  fill('Contraseña', credentials.password)
  fireEvent.click(screen.getByRole('button', { name: 'Registrarme' }))
  expect(await screen.findByText('Solicitud recibida.')).toBeVisible()

  fill('Contraseña', credentials.password)
  fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  const localPicker = await screen.findByRole('combobox', { name: 'Local activo' })
  await waitFor(() => expect(localPicker).toBeEnabled())
  fireEvent.change(localPicker, { target: { value: '2' } })
  expect(await screen.findByRole('heading', { name: 'Bienvenido a Bar del puerto' })).toBeVisible()
  const create = screen.getByRole('button', { name: 'Crear local' })
  expect(screen.queryByRole('form', { name: 'Nuevo local' })).not.toBeInTheDocument()
  fireEvent.click(create)
  expect(screen.getByRole('form', { name: 'Nuevo local' })).toBeVisible()
  expect(screen.getByLabelText('Nombre del local')).toHaveFocus()
  fill('Nombre del local', 'Borrador')
  fill('Tipo de local', 'privado')
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
  await waitFor(() => expect(create).toHaveFocus())
  expect(screen.getByRole('combobox', { name: 'Local activo' })).toHaveValue('2')
  expect(screen.queryByRole('form', { name: 'Nuevo local' })).not.toBeInTheDocument()

  fireEvent.click(create)
  expect(screen.getByLabelText('Nombre del local')).toHaveValue('')
  expect(screen.getByLabelText('Tipo de local')).toHaveValue('establecimiento')
  fill('Nombre del local', 'Patio')
  fill('Tipo de local', 'privado')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar local' }))
  expect(await screen.findByRole('heading', { name: 'Bienvenido a Patio' })).toBeVisible()
  expect(screen.getByRole('combobox', { name: 'Local activo' })).toHaveValue('3')
  expect(screen.queryByRole('form', { name: 'Nuevo local' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
  expect(await screen.findByText('Cerraste sesión.')).toBeVisible()
  expect(currentToken).toBe(4)
})

it('orienta la creación del primer local y vuelve al login si vence la sesión al guardar', async () => {
  const user = { id: '1', email: 'ana@example.com' }
  const fetch = vi.fn(async (path, options) => {
    switch (options.method + ' ' + path) {
      case 'GET /api/auth/session': return response(200, { user })
      case 'GET /api/locals': return response(200, { locals: [] })
      case 'GET /api/csrf': return response(200, { csrfToken: 'token-1' })
      case 'POST /api/locals':
        expect(options.headers['X-CSRF-Token']).toBe('token-1')
        return response(401, { error: 'Sesión vencida' })
      default: throw new Error('Solicitud inesperada')
    }
  })
  vi.stubGlobal('fetch', fetch)
  render(<App />)
  expect(await screen.findByRole('heading', { name: /Todavía no tenés locales/ })).toBeVisible()
  expect(screen.queryByLabelText('Nombre del local')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Crear local' }))
  fill('Nombre del local', 'Patio')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar local' }))
  expect(await screen.findByRole('heading', { name: 'Iniciá sesión' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Crear local' })).not.toBeInTheDocument()
})

it('restaura el último local elegido desde la lista de membresías tras recargar', async () => {
  const user = { id: '5', email: 'ana@example.com' }
  const local = { id: '9', nombre: 'La terraza', tipo: 'establecimiento', rol: 'encargado' }
  window.localStorage.setItem('barflow.activeLocal.5', '9')
  const fetch = vi.fn(async (path, options) => {
    switch (options.method + ' ' + path) {
      case 'GET /api/auth/session': return response(200, { user })
      case 'GET /api/locals': return response(200, { locals: [local] })
      case 'GET /api/locals/9/catalog': return response(200, { bebidas: [], presentaciones: [] })
      case 'GET /api/locals/9/locations': return response(200, { ubicaciones: [] })
      case 'GET /api/locals/9/events': return response(200, { eventos: [] })
      case 'GET /api/locals/9/purchase-lists': return response(200, { listas: [] })
      default: throw new Error('Solicitud inesperada: ' + path)
    }
  })
  vi.stubGlobal('fetch', fetch)
  render(<App />)

  expect(await screen.findByRole('heading', { name: 'Bienvenido a La terraza' })).toBeVisible()
  expect(screen.getByRole('combobox', { name: 'Local activo' })).toHaveValue('9')
  expect(fetch).not.toHaveBeenCalledWith('/api/locals/9', expect.anything())
})

it('vuelve al login cuando la sesión restaurada ya no permite listar locales', async () => {
  vi.stubGlobal('fetch', vi.fn(async (path) => (
    path.endsWith('/auth/session')
      ? response(200, { user: { id: '1', email: 'ana@example.com' } })
      : response(401, { error: 'Sesión vencida' })
  )))
  render(<App />)
  expect(await screen.findByText('Tu sesión terminó. Volvé a ingresar.')).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Iniciá sesión' })).toBeVisible()
})

it('limpia el enlace, conserva la invitación durante registro y login y abre el local aceptado', async () => {
  const token = 'A'.repeat(43)
  const user = { id: '1', email: 'ana@example.com' }
  const local = { id: '7', nombre: 'Patio', tipo: 'privado', rol: 'encargado' }
  const credentials = { email: user.email, password: 'Clave123' }
  const shortPassword = 'Clave12'
  const passwordError = 'La contraseña debe tener entre 8 y 128 caracteres.'
  window.history.replaceState(null, '', '/#invitacion=' + token)
  let csrf = 0
  vi.stubGlobal('fetch', vi.fn(async (path, request) => {
    expect(window.location.hash).toBe('')
    expect(path).not.toContain(token)
    if (request.method === 'POST') expect(request.headers['X-CSRF-Token']).toBe('csrf-' + csrf)
    switch (request.method + ' ' + path) {
      case 'GET /api/auth/session': return response(401, {})
      case 'GET /api/csrf': return response(200, { csrfToken: 'csrf-' + ++csrf })
      case 'POST /api/invitations/preview':
        expect(JSON.parse(request.body)).toEqual({ token })
        return response(200, { invitation: { local: { nombre: local.nombre } } })
      case 'POST /api/auth/register': {
        const payload = JSON.parse(request.body)
        expect(payload.email).toBe(credentials.email)
        if (payload.password === shortPassword) return response(400, { error: passwordError })
        expect(payload).toEqual(credentials)
        return response(202, { message: 'Solicitud recibida.' })
      }
      case 'POST /api/auth/login':
        expect(JSON.parse(request.body)).toEqual(credentials)
        return response(200, { user })
      case 'POST /api/invitations/accept':
        expect(JSON.parse(request.body)).toEqual({ token })
        return response(201, { local })
      case 'GET /api/locals': return response(200, { locals: [local] })
      case 'GET /api/locals/7/catalog': return response(200, { bebidas: [], presentaciones: [] })
      case 'GET /api/locals/7/locations': return response(200, { ubicaciones: [] })
      case 'GET /api/locals/7/events': return response(200, { eventos: [] })
      case 'GET /api/locals/7/purchase-lists': return response(200, { listas: [] })
      default: throw new Error('Solicitud inesperada')
    }
  }))
  render(<App />)
  expect(await screen.findByText('Patio')).toBeVisible()
  expect(window.location.hash).toBe('')
  expect(document.body.textContent).not.toContain(token)
  fireEvent.click(screen.getByRole('button', { name: 'Crear una cuenta' }))
  expect(screen.getByText('Usá entre 8 y 128 caracteres.')).toBeVisible()
  fill('Correo electrónico', credentials.email)
  fill('Contraseña', shortPassword)
  fireEvent.click(screen.getByRole('button', { name: 'Registrarme' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(passwordError)
  fill('Contraseña', credentials.password)
  fireEvent.click(screen.getByRole('button', { name: 'Registrarme' }))
  expect(await screen.findByText('Solicitud recibida.')).toBeVisible()
  fill('Contraseña', credentials.password)
  fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Aceptar invitación' }))
  expect(await screen.findByRole('heading', { name: 'Bienvenido a Patio' })).toBeVisible()
  expect(screen.queryByRole('heading', { name: 'Invitación a un local' })).not.toBeInTheDocument()
  expect(screen.queryByText('Invitaciones para encargados')).not.toBeInTheDocument()
  expect(csrf).toBe(5)
})

it('permite abrir una invitación inválida en la pestaña actual y muestra un error seguro', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => response(401, {})))
  render(<App />)
  await screen.findByRole('heading', { name: 'Iniciá sesión' })
  act(() => {
    window.history.replaceState(null, '', '/#invitacion=inv%C3%A1lida')
    window.dispatchEvent(new Event('hashchange'))
  })
  expect(await screen.findByRole('alert')).toHaveTextContent('Invitación no disponible.')
  expect(window.location.hash).toBe('')
  fireEvent.click(screen.getByRole('button', { name: 'Salir de la invitación' }))
  expect(screen.getByRole('heading', { name: 'Iniciá sesión' })).toBeVisible()
  expect(fetch).toHaveBeenCalledTimes(1)
})

it('permite al dueño generar, copiar y revocar una invitación', async () => {
  const local = { id: '7', nombre: 'Patio', tipo: 'privado', rol: 'dueno' }
  const user = { id: '1', email: 'ana@example.com' }
  const invitation = { id: '11', estado: 'pendiente', vence_en: '2026-12-14T12:00:00+00:00' }
  const enlace = window.location.origin + '/#invitacion=' + 'B'.repeat(43)
  const writeText = vi.fn(async () => {})
  const clipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard')
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  let csrf = 0
  vi.stubGlobal('fetch', vi.fn(async (path, request) => {
    if (request.method === 'POST') expect(request.headers['X-CSRF-Token']).toBe('csrf-' + csrf)
    switch (request.method + ' ' + path) {
      case 'GET /api/auth/session': return response(200, { user })
      case 'GET /api/locals': return response(200, { locals: [local] })
      case 'GET /api/locals/7': return response(200, { local })
      case 'GET /api/locals/7/catalog': return response(200, { bebidas: [], presentaciones: [] })
      case 'GET /api/locals/7/locations': return response(200, { ubicaciones: [] })
      case 'GET /api/locals/7/events': return response(200, { eventos: [] })
      case 'GET /api/locals/7/purchase-lists': return response(200, { listas: [] })
      case 'GET /api/locals/7/invitations': return response(200, { invitations: [] })
      case 'GET /api/csrf': return response(200, { csrfToken: 'csrf-' + ++csrf })
      case 'POST /api/locals/7/invitations': return response(201, { invitation, enlace })
      case 'POST /api/locals/7/invitations/11/revoke':
        return response(200, { invitation: { ...invitation, estado: 'revocada' } })
      default: throw new Error('Solicitud inesperada')
    }
  }))
  try {
    render(<App />)
    const localPicker = await screen.findByRole('combobox', { name: 'Local activo' })
    await waitFor(() => expect(localPicker).toBeEnabled())
    fireEvent.change(localPicker, { target: { value: '7' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Invitaciones' }))
    expect(await screen.findByText('Todavía no hay invitaciones.')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Generar invitación' }))
    expect(await screen.findByLabelText('Enlace de invitación')).toHaveValue(enlace)
    fireEvent.click(screen.getByRole('button', { name: 'Copiar enlace' }))
    expect(await screen.findByText('Enlace copiado.')).toBeVisible()
    expect(writeText).toHaveBeenCalledWith(enlace)
    fireEvent.click(screen.getByRole('button', { name: 'Revocar invitación 11' }))
    expect(await screen.findByText('Invitación 11 · Revocada')).toBeVisible()
    expect(screen.queryByLabelText('Enlace de invitación')).not.toBeInTheDocument()
    expect(csrf).toBe(2)
  } finally {
    if (clipboard) Object.defineProperty(navigator, 'clipboard', clipboard)
    else delete navigator.clipboard
  }
})
