import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import AppShell from './AppShell.jsx'

const entries = [
  { id: 'dashboard', label: 'Dashboard', icon: '⌂' },
  { id: 'catalog', label: 'Catálogo', icon: '◈' },
]

afterEach(() => vi.unstubAllGlobals())

function mockMobileViewport() {
  const media = new EventTarget()
  media.matches = true
  vi.stubGlobal('matchMedia', () => media)
  return media
}

function renderShell(overrides = {}) {
  const props = {
    entries,
    section: 'dashboard',
    onSectionChange: vi.fn(),
    local: { id: '7', nombre: 'Bar del puerto', rol: 'dueno' },
    locals: [
      { id: '7', nombre: 'Bar del puerto' },
      { id: '8', nombre: 'Patio' },
    ],
    user: { email: 'ana@example.com' },
    pending: false,
    onLocalChange: vi.fn(),
    onLogout: vi.fn(),
    children: <p>Vista activa</p>,
    ...overrides,
  }
  return { ...render(<AppShell {...props} />), props }
}

it('muestra navegación, local y cuenta reales con acciones accesibles', () => {
  const { props } = renderShell()
  expect(screen.getByRole('complementary')).toBeVisible()
  expect(screen.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Dashboard' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('combobox', { name: 'Local activo' })).toHaveValue('7')
  expect(screen.getByText('ana@example.com')).toBeVisible()
  expect(screen.getByRole('main')).toHaveTextContent('Vista activa')

  fireEvent.change(screen.getByRole('combobox', { name: 'Local activo' }), { target: { value: '8' } })
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
  expect(props.onLocalChange).toHaveBeenCalledWith('8')
  expect(props.onLogout).toHaveBeenCalledOnce()
})

it('contiene Tab y Shift+Tab en el diálogo y restaura el foco con Escape', () => {
  mockMobileViewport()
  renderShell()
  const toggle = screen.getByRole('button', { name: 'Abrir menú' })
  const main = screen.getByRole('main').parentElement
  fireEvent.click(toggle)
  const dialog = screen.getByRole('dialog', { name: 'Menú principal' })
  const [close, dashboard, catalog] = within(dialog).getAllByRole('button')

  expect(toggle).toHaveAttribute('aria-expanded', 'true')
  expect(dialog).toHaveAttribute('aria-modal', 'true')
  expect(main).toHaveAttribute('inert')
  expect(close).toHaveFocus()

  for (const control of [dashboard, catalog, close, dashboard]) {
    expect(fireEvent.keyDown(document.activeElement, { key: 'Tab' })).toBe(false)
    expect(control).toHaveFocus()
  }
  for (const control of [close, catalog, dashboard, close]) {
    expect(fireEvent.keyDown(document.activeElement, { key: 'Tab', shiftKey: true })).toBe(false)
    expect(control).toHaveFocus()
  }

  fireEvent.keyDown(document.activeElement, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(main).not.toHaveAttribute('inert')
  expect(toggle).toHaveFocus()
  expect(fireEvent.keyDown(toggle, { key: 'Tab' })).toBe(true)
})

it('permite cerrar y reabrir el menú, y al navegar enfoca el encabezado de la vista', () => {
  mockMobileViewport()
  const { props, rerender } = renderShell()
  const toggle = screen.getByRole('button', { name: 'Abrir menú' })
  for (let attempt = 0; attempt < 2; attempt++) {
    fireEvent.click(toggle)
    fireEvent.click(screen.getByRole('button', { name: 'Cerrar menú' }))
    expect(toggle).toHaveFocus()
  }

  fireEvent.click(toggle)
  fireEvent.click(screen.getByRole('button', { name: 'Catálogo' }))
  expect(props.onSectionChange).toHaveBeenCalledWith('catalog')
  expect(toggle).toHaveAttribute('aria-expanded', 'false')

  rerender(<AppShell {...props} section="catalog" />)
  expect(screen.getByRole('button', { name: 'Catálogo' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('heading', { level: 1, name: 'Catálogo' })).toHaveFocus()
})

it('restaura la navegación de escritorio si cambia el ancho con el menú abierto', () => {
  const mobile = mockMobileViewport()
  const { props } = renderShell()
  fireEvent.click(screen.getByRole('button', { name: 'Abrir menú' }))

  act(() => {
    mobile.matches = false
    mobile.dispatchEvent(Object.assign(new Event('change'), { matches: false }))
  })

  const dashboard = screen.getByRole('button', { name: 'Dashboard' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(dashboard).toHaveFocus()
  expect(fireEvent.keyDown(dashboard, { key: 'Tab' })).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'Catálogo' }))
  expect(props.onSectionChange).toHaveBeenCalledWith('catalog')
})

it('mantiene disponible el cierre aunque todavía no haya un local seleccionado', () => {
  mockMobileViewport()
  renderShell({ local: null })
  const toggle = screen.getByRole('button', { name: 'Abrir menú' })
  fireEvent.click(toggle)
  const close = screen.getByRole('button', { name: 'Cerrar menú' })

  expect(screen.getByRole('button', { name: 'Dashboard' })).toBeDisabled()
  expect(close).toHaveFocus()
  fireEvent.keyDown(close, { key: 'Tab' })
  fireEvent.keyDown(close, { key: 'Tab', shiftKey: true })
  expect(close).toHaveFocus()
  fireEvent.click(close)
  expect(toggle).toHaveFocus()
})
