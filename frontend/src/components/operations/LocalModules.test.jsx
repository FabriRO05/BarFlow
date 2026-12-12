import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import LocalModules from './LocalModules.jsx'

const base = '/api/locals/7'
const drink = { id: '1', nombre: 'Agua', marca: '', categoria: 'Agua', grado_alcoholico: null, servicio_ml: 250 }
const format = { id: '2', bebida_id: '1', envase: 'Botella', volumen_ml: 500 }

afterEach(() => vi.unstubAllGlobals())

function response(body, status = 200) {
  return { ok: status < 400, status, json: async () => body }
}

function mockApi(routes) {
  const fetch = vi.fn(async (path, options) => {
    if (path === '/api/csrf') return response({ csrfToken: 'csrf-de-prueba' })
    expect(path).toMatch(/^\/api\/locals\/7\//)
    if (options.method !== 'GET') {
      expect(options.headers['X-CSRF-Token']).toBe('csrf-de-prueba')
      expect(options.credentials).toBe('same-origin')
    }
    const route = routes[options.method + ' ' + path.slice(base.length)]
    if (!route) throw Error('Ruta de prueba inesperada')
    return route(options.body === undefined ? undefined : JSON.parse(options.body))
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function open(role, section) {
  render(<LocalModules local={{ id: '7', rol: role }} onSessionEnd={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: section }))
}

function fill(label, value) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

it('el dueño carga y edita un costo en pesos y distingue cero de un costo sin cargar', async () => {
  const rows = []
  let copied = false
  mockApi({
    'GET /invitations': () => response({ invitations: [] }),
    'GET /catalog': () => response({ bebidas: copied ? [drink] : [], presentaciones: rows }),
    'POST /catalog/import': () => {
      copied = true
      return response({ copiadas: { bebidas: 1, presentaciones: 0 } })
    },
    'POST /presentations': (payload) => {
      expect(payload).toEqual({ bebida_id: '1', envase: 'Botella', volumen_ml: 500, costo: '12.25' })
      rows.push({ ...format, costo: payload.costo })
      return response({ presentacion: rows[0] }, 201)
    },
    'PUT /presentations/2': (payload) => {
      expect(payload).toEqual({ envase: 'Botella', volumen_ml: 500, costo: payload.costo })
      rows[0] = { ...format, costo: payload.costo === '0' ? '0.00' : payload.costo || null }
      return response({ presentacion: rows[0] })
    },
  })
  open('dueno', 'Catálogo')
  fireEvent.click(await screen.findByRole('button', { name: 'Copiar catálogo base' }))
  expect(await screen.findByRole('heading', { name: 'Agua' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Nueva presentación' }))
  fill('Bebida', '1')
  fill('Tipo de envase', 'Botella')
  fill('Volumen del envase (ml)', '500')
  fill('Costo por envase (ARS)', '12.25')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText(/ARS\s*12,25/)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Editar presentación' }))
  expect(screen.getByLabelText('Costo por envase (ARS)')).toHaveValue(12.25)
  fill('Costo por envase (ARS)', '39.95')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText(/ARS\s*39,95/)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Editar presentación' }))
  fill('Costo por envase (ARS)', '0')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText(/ARS\s*0,00/)).toBeVisible()
  expect(screen.queryByText('Costo sin cargar')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Editar presentación' }))
  fill('Costo por envase (ARS)', '')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText('Costo sin cargar')).toBeVisible()
})

it('guía al dueño desde una bebida sin presentación hasta la primera entrada del local', async () => {
  const beverages = []
  const presentations = []
  const locations = []
  const stock = []
  const movements = []
  mockApi({
    'GET /invitations': () => response({ invitations: [] }),
    'GET /catalog': () => response({ bebidas: beverages, presentaciones: presentations }),
    'POST /beverages': (payload) => {
      expect(payload).toMatchObject({ nombre: 'Agua', categoria: 'Agua' })
      beverages.push(drink)
      return response({ bebida: drink }, 201)
    },
    'POST /presentations': (payload) => {
      expect(payload).toEqual({ bebida_id: '1', envase: 'Botella', volumen_ml: 500, costo: '' })
      const row = { ...format, costo: null }
      presentations.push(row)
      return response({ presentacion: row }, 201)
    },
    'GET /locations': () => response({ ubicaciones: locations }),
    'POST /locations': (payload) => {
      const location = { id: '3', ...payload }
      locations.push(location)
      return response({ ubicacion: location }, 201)
    },
    'GET /stock': () => response({ existencias: stock }),
    'GET /movements': () => response({ movimientos: movements }),
    'POST /movements': (payload) => {
      expect(stock).toHaveLength(0)
      expect(payload).toEqual({ presentacion_id: '2', ubicacion_id: '3', tipo: 'entrada', cantidad: 3, motivo: 'Primera entrada' })
      const item = { id: '4', presentacion_id: '2', ubicacion_id: '3', cantidad: 3, minimo: 0, alerta: false }
      const movement = {
        ...payload, id: '5', usuario_id: '8', delta: 3, anterior: 0, resultante: 3, creado_en: '2027-01-01T12:00:00Z',
      }
      stock.push(item)
      movements.push(movement)
      return response({ existencia: item, movimiento: movement }, 201)
    },
  })
  open('dueno', 'Catálogo')
  fireEvent.click(await screen.findByRole('button', { name: 'Nueva bebida' }))
  fill('Nombre de la bebida', 'Agua')
  fill('Categoría', 'Agua')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByRole('heading', { name: 'Agua' })).toBeVisible()

  fireEvent.click(screen.getByRole('button', { name: 'Inventario' }))
  expect(await screen.findByText(/tiene que tener una presentación en Catálogo/)).toBeVisible()
  expect(screen.getByText('Creá una ubicación antes de registrar un movimiento.')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Registrar movimiento' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Nueva ubicación' }))
  fill('Nombre de la ubicación', 'Barra')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await screen.findByRole('button', { name: 'Editar ubicación' })
  expect(screen.queryByText('Creá una ubicación antes de registrar un movimiento.')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Registrar movimiento' })).toBeDisabled()

  fireEvent.click(screen.getByRole('button', { name: 'Catálogo' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Agregar presentación' }))
  expect(screen.getByLabelText('Bebida')).toHaveValue('1')
  fill('Tipo de envase', 'Botella')
  fill('Volumen del envase (ml)', '500')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText('Costo sin cargar')).toBeVisible()

  fireEvent.click(screen.getByRole('button', { name: 'Inventario' }))
  expect(await screen.findByText('Sin existencias registradas para esta selección.')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Registrar movimiento' }))
  expect(screen.getByRole('option', { name: 'Agua · Botella 500 ml' })).toBeVisible()
  fill('Presentación para el inventario', '2')
  fill('Ubicación para el inventario', '3')
  fill('Tipo de movimiento', 'entrada')
  fill('Cantidad de envases (ajuste con signo)', '3')
  fill('Motivo', 'Primera entrada')
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar movimiento' }))
  expect(await screen.findByText(/Primera entrada · usuario 8/)).toBeVisible()
})

it('el encargado registra una salida y ve la alerta de stock sin acciones financieras', async () => {
  let stock = 3
  const movements = []
  mockApi({
    'GET /catalog': () => response({ bebidas: [drink], presentaciones: [format] }),
    'GET /locations': () => response({ ubicaciones: [{ id: '3', nombre: 'Barra' }] }),
    'GET /stock': () => response({ existencias: [{
      id: '4', presentacion_id: '2', ubicacion_id: '3', cantidad: stock, minimo: 2, alerta: stock < 2,
    }] }),
    'GET /movements': () => response({ movimientos: movements }),
    'POST /movements': (payload) => {
      expect(payload).toEqual({ tipo: 'salida', presentacion_id: '2', ubicacion_id: '3', cantidad: 2, motivo: 'Servicio' })
      stock -= payload.cantidad
      movements.push({
        ...payload, id: '8', usuario_id: '5', delta: -2, anterior: 3, resultante: 1, creado_en: '2027-01-01T12:00:00Z',
      })
      return response({ movimiento: movements[0] }, 201)
    },
  })
  open('encargado', 'Inventario')
  expect(screen.queryByRole('button', { name: 'Invitaciones' })).not.toBeInTheDocument()
  fireEvent.click(await screen.findByRole('button', { name: 'Registrar movimiento' }))
  fill('Presentación para el inventario', '2')
  fill('Ubicación para el inventario', '3')
  fill('Tipo de movimiento', 'salida')
  fill('Cantidad de envases (ajuste con signo)', '2')
  fill('Motivo', 'Servicio')
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar movimiento' }))
  expect(await screen.findByText('Stock bajo')).toBeVisible()
  expect(screen.getByText(/Servicio · usuario 5/)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Catálogo' }))
  expect(await screen.findByRole('heading', { name: 'Agua' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Editar presentación' })).not.toBeInTheDocument()
  expect(screen.queryByText(/Costo por envase|Costo sin cargar/)).not.toBeInTheDocument()
})

it('el dueño calcula por porciones aun para bebidas alcohólicas y conserva el resultado histórico', async () => {
  let event
  const versions = []
  const wine = { ...drink, nombre: 'Vino', categoria: 'Vino', grado_alcoholico: '12.50' }
  const baseResult = {
    unidades_totales: 24, parametros: { adultos: 6, duracion_minutos: 240, consumo: 'normal' },
    necesidades: [{
      bebida_nombre: 'Vino', bebida_marca: '', envase: 'Botella', presentacion_id: '2',
      volumen_envase_ml: 500, porcentaje: '100', unidades: 24, volumen_total_ml: '6000',
      estimada: '12', ajustada: null, stock: '2', faltante: '10',
    }],
  }
  mockApi({
    'GET /invitations': () => response({ invitations: [] }),
    'GET /catalog': () => response({ bebidas: [wine], presentaciones: [format] }),
    'GET /events': () => response({ eventos: event ? [event] : [] }),
    'POST /events': (fields) => {
      expect(fields).toMatchObject({ nombre: 'Fiesta', adultos: 6, duracion_minutos: 240, consumo: 'normal' })
      event = { ...fields, id: '9', estado: 'borrador', version_vigente: null }
      return response({ evento: event }, 201)
    },
    'GET /events/9': () => response({ evento: event }),
    'GET /events/9/calculations': () => response({ versiones: [...versions].reverse() }),
    'POST /events/9/calculations': ({ distribucion }) => {
      expect(distribucion).toEqual([{ presentacion_id: '2', porcentaje: '100', modo_servicio: 'porcion' }])
      versions.push({ ...baseResult, tipo: 'clasico', version: 1 })
      event = { ...event, estado: 'calculado', version_vigente: 1 }
      return response({ calculo: versions[0] }, 201)
    },
    'GET /events/9/calculations/1': () => response({ calculo: versions[0] }),
    'GET /events/9/calculations/2': () => response({ calculo: versions[1] }),
    'POST /events/9/calculations/1/adjustments': ({ ajustes }) => {
      expect(ajustes).toEqual([{ presentacion_id: '2', cantidad: '14' }])
      versions.push({ ...baseResult, tipo: 'ajuste', version: 2, necesidades: [{
        ...baseResult.necesidades[0], ajustada: '14', faltante: '12',
      }] })
      event = { ...event, version_vigente: 2 }
      return response({ calculo: versions[1] }, 201)
    },
  })
  open('dueno', 'Eventos')
  fireEvent.click(await screen.findByRole('button', { name: 'Nuevo evento' }))
  fill('Nombre del evento', 'Fiesta')
  fill('Tipo de evento', 'Privado')
  fill('Fecha y hora local', '2027-01-02T21:00')
  fill('Cantidad de adultos', '6')
  fill('Duración (minutos)', '240')
  fireEvent.click(screen.getByRole('button', { name: 'Crear borrador' }))
  expect(await screen.findByRole('heading', { name: 'Fiesta' })).toBeVisible()
  fill('Bebida 1', '1')
  fill('Presentación 1', '2')
  expect(screen.queryByLabelText('Modo de servicio 1')).not.toBeInTheDocument()
  expect(screen.queryByRole('option', { name: /trago/i })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar cálculo' }))
  expect(await screen.findByText(/Faltan 10/)).toBeVisible()
  fill('Ajuste de envases para Vino', '14')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar ajustes como nueva versión' }))
  expect(await screen.findByText(/Ajustados 14/)).toBeVisible()
  fill('Versión del cálculo', '1')
  expect(await screen.findByText(/Faltan 10/)).toBeVisible()
  await waitFor(() => expect(screen.queryByRole('button', { name: /Guardar ajustes/ })).not.toBeInTheDocument())
})
