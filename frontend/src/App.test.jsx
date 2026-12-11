import { render, screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import App from './App.jsx'

it('muestra el nombre, el encabezado y la descripción de BarFlow', () => {
  render(<App />)

  const welcome = within(screen.getByRole('main'))

  expect(welcome.getByText('BarFlow', { exact: true })).toBeVisible()
  expect(welcome.getByRole('heading', { level: 1, name: 'Bienvenido a BarFlow' })).toBeVisible()
  expect(welcome.getByText(
    'Planificá las bebidas de tus eventos y organizá el inventario y las compras de tu local.',
  )).toBeVisible()
})
