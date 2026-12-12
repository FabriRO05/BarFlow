import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import App from './App.jsx'

afterEach(() => vi.unstubAllGlobals())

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
      case 'POST /api/auth/register': return response(202, { message: 'Solicitud recibida.' })
      case 'POST /api/auth/login': return response(200, { user })
      case 'GET /api/locals': return response(200, { locals: [bar] })
      case 'GET /api/locals/2': return response(200, { local: bar })
      case 'POST /api/locals':
        expect(JSON.parse(options.body)).toEqual({ nombre: 'Patio', tipo: 'privado' })
        return response(201, { local: patio })
      case 'POST /api/auth/logout': return response(204)
      default: throw new Error('Solicitud inesperada')
    }
  })
  vi.stubGlobal('fetch', fetch)
  render(<App />)

  expect(within(screen.getByRole('main')).getByText('BarFlow')).toBeVisible()
  await screen.findByRole('heading', { name: 'Iniciá sesión' })
  fireEvent.click(screen.getByRole('button', { name: 'Crear una cuenta' }))
  fill('Correo electrónico', user.email)
  fill('Contraseña', 'frase de prueba para registro')
  fireEvent.click(screen.getByRole('button', { name: 'Registrarme' }))
  expect(await screen.findByText('Solicitud recibida.')).toBeVisible()

  fill('Contraseña', 'frase de prueba para registro')
  fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  fireEvent.click(await screen.findByRole('button', { name: /Bar del puerto/ }))
  expect(await screen.findByRole('heading', { name: 'Bar del puerto' })).toBeVisible()
  fill('Nombre del local', 'Patio')
  fill('Tipo de local', 'privado')
  fireEvent.click(screen.getByRole('button', { name: 'Crear local' }))
  expect(await screen.findByRole('heading', { name: 'Patio' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
  expect(await screen.findByText('Cerraste sesión.')).toBeVisible()
  expect(currentToken).toBe(4)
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
