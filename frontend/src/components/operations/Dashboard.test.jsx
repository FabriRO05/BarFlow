import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import Dashboard from './Dashboard.jsx'

it('resume datos de los módulos existentes y ofrece accesos directos', async () => {
  const client = {
    catalog: vi.fn(async () => ({ bebidas: [{ id: '1' }, { id: '2' }], presentaciones: [{ id: '3' }] })),
    read: vi.fn(async (path) => {
      if (path === '/locations') return { ubicaciones: [{ id: '4' }, { id: '5' }] }
      if (path === '/events') return { eventos: [{ id: '6' }] }
      if (path === '/purchase-lists') return { listas: [] }
      throw new Error('Ruta inesperada')
    }),
  }
  const onNavigate = vi.fn()
  render(<Dashboard client={client} local={{ nombre: 'Bar del puerto', rol: 'encargado' }}
    onSessionEnd={vi.fn()} onNavigate={onNavigate} />)

  expect(await screen.findByText('2 bebidas · 1 presentación')).toBeVisible()
  expect(screen.getByText('2', { selector: 'strong' })).toBeVisible()
  expect(screen.getByText('1', { selector: 'strong' })).toBeVisible()
  expect(screen.getByText('0', { selector: 'strong' })).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Bienvenido a Bar del puerto' })).toBeVisible()
  expect(screen.getByRole('button', { name: /Recepciones/ })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: /Inventario/ }))
  expect(onNavigate).toHaveBeenCalledWith('stock')
  expect(client.read).toHaveBeenCalledTimes(3)
})

it.each([0, 2])('usa el plural para %i presentaciones del catálogo', async (count) => {
  const client = {
    catalog: async () => ({ bebidas: [], presentaciones: Array.from({ length: count }) }),
    read: async () => ({ ubicaciones: [], eventos: [], listas: [] }),
  }
  render(<Dashboard client={client} local={{ nombre: 'Patio', rol: 'dueno' }}
    onSessionEnd={vi.fn()} onNavigate={vi.fn()} />)

  expect(await screen.findByText(`0 bebidas · ${count} presentaciones`)).toBeVisible()
})

it('mantiene accesos útiles y señala cuando el resumen no puede cargarse', async () => {
  const client = {
    catalog: vi.fn(async () => { throw new Error('fallo') }),
    read: vi.fn(),
  }
  render(<Dashboard client={client} local={{ nombre: 'Patio', rol: 'dueno' }}
    onSessionEnd={vi.fn()} onNavigate={vi.fn()} />)
  expect(await screen.findByRole('alert')).toBeVisible()
  expect(screen.getAllByText('No disponible')).toHaveLength(4)
  expect(screen.getByRole('button', { name: /Compras/ })).toBeVisible()
})
