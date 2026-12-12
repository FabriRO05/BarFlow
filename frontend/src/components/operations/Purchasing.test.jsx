import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import LocalModules from './LocalModules.jsx'

const prefix = '/api/locals/7'
const item = {
  id: '3', presentacion_id: '8', bebida_nombre: 'Agua', bebida_marca: '', envase: 'Botella', volumen_envase_ml: 500,
  cantidad_planificada: '5', comprado_en: '2026-12-12T10:00:00Z', cantidad_recibida: '0', cantidad_pendiente: '5',
}
const ownerItem = {
  ...item, cantidad_objetivo: '5', stock_observado: '0', cantidad_sugerida: '5',
  costo_unitario_estimado: '0.00', subtotal_estimado: '0.00', costo_unitario_compra: null,
}
const activeList = { id: '1', tipo: 'reposicion', titulo: 'Barra del sábado', estado: 'activa' }

function response(json, status = 200) {
  return { ok: status < 400, status, json: async () => json }
}

function mockApi(routes) {
  const fetch = vi.fn(async (path, options) => {
    if (path === '/api/csrf') return response({ csrfToken: 'csrf-de-prueba' })
    expect(path.startsWith(prefix + '/')).toBe(true)
    if (options.method !== 'GET') expect(options.headers['X-CSRF-Token']).toBe('csrf-de-prueba')
    const route = routes[options.method + ' ' + path.slice(prefix.length)]
    if (!route) throw Error('Solicitud no prevista: ' + path)
    return route(options.body ? JSON.parse(options.body) : undefined, options.headers)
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

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('el encargado confirma una entrega repartida y conserva la clave al reintentar', async () => {
  const history = []
  const keys = []
  mockApi({
    'GET /purchase-lists': () => response({ listas: [activeList] }),
    'GET /purchase-lists/1': () => response({ lista: {
      ...activeList, items: [{ ...item, cantidad_recibida: history.length ? '3' : '0', cantidad_pendiente: history.length ? '2' : '5' }],
    } }),
    'GET /purchase-lists/1/receipts': () => response({ recepciones: history }),
    'GET /locations': () => response({ ubicaciones: [{ id: '1', nombre: 'Barra' }, { id: '2', nombre: 'Depósito' }] }),
    'POST /purchase-lists/1/receipts': (body, headers) => {
      keys.push(headers['Idempotency-Key'])
      expect(keys.at(-1)).toMatch(/^[0-9a-f-]{36}$/)
      expect(body.items).toEqual([
        { item_lista_id: '3', ubicacion_id: '1', cantidad: '1' },
        { item_lista_id: '3', ubicacion_id: '2', cantidad: '2' },
      ])
      if (keys.length === 1) return response({ error: 'Conflicto de prueba' }, 409)
      history.push({
        id: '5', confirmado_en: '2026-12-12T12:00:00Z', confirmado_por: '6',
        items: [{ ...body.items[0], ubicacion_nombre: 'Barra', movimiento_stock_id: '11' },
                { ...body.items[1], ubicacion_nombre: 'Depósito', movimiento_stock_id: '12' }],
      })
      return response({ recepcion: history[0] }, 201)
    },
  })
  open('encargado', 'Recepciones')
  fireEvent.click(await screen.findByRole('button', { name: /Barra del sábado/ }))
  fireEvent.click(await screen.findByRole('button', { name: 'Agregar línea de recepción' }))
  fill('Ítem recibido 1', '3')
  fill('Ubicación de destino 1', '1')
  fill('Cantidad recibida 1', '1')
  fill('Ítem recibido 2', '3')
  fill('Ubicación de destino 2', '2')
  fill('Cantidad recibida 2', '2')
  expect(screen.queryByRole('button', { name: 'Descargar CSV' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Descargar PDF' })).not.toBeInTheDocument()
  expect(screen.queryByText(/Costo|Total estimado/)).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar recepción' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Conflicto de prueba')
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar recepción' }))
  expect(await screen.findByText(/Pendiente 2/)).toBeVisible()
  expect(await screen.findByText(/Depósito · Movimiento 12/)).toBeVisible()
  expect(keys).toEqual([keys[0], keys[0]])
})

it('el dueño abre Compras desde una versión histórica seleccionada', async () => {
  const list = { ...activeList, tipo: 'evento', estado: 'cerrada', revision: 2, version: 1, moneda: 'ARS',
    total_estimado_conocido: '0.00', lineas_sin_precio: 0, items: [ownerItem] }
  const event = { id: '4', nombre: 'Cumpleaños', estado: 'calculado', fecha: '2026-12-12T12:00:00Z',
    adultos: 8, duracion_minutos: 240, version_vigente: 2 }
  const calculation = { unidades_totales: 32, parametros: { adultos: 8, duracion_minutos: 240, consumo: 'normal' }, necesidades: [] }
  const fetch = mockApi({
    'GET /invitations': () => response({ invitations: [] }),
    'GET /catalog': () => response({ bebidas: [], presentaciones: [] }),
    'GET /events': () => response({ eventos: [event] }),
    'GET /events/4': () => response({ evento: event }),
    'GET /events/4/calculations': () => response({ versiones: [{ version: 2 }, { version: 1 }] }),
    'GET /events/4/calculations/2': () => response({ calculo: calculation }),
    'GET /events/4/calculations/1': () => response({ calculo: calculation }),
    'POST /purchase-lists': (body, headers) => {
      expect(body).toEqual({ tipo: 'evento', evento_id: '4', version: 1 })
      expect(headers['Idempotency-Key']).toBeTruthy()
      return response({ lista: list }, 201)
    },
    'GET /purchase-lists': () => response({ listas: [list] }),
    'GET /purchase-lists/1': () => response({ lista: list }),
    'GET /purchase-lists/1/receipts': () => response({ recepciones: [] }),
  })
  open('dueno', 'Eventos')
  fireEvent.click(await screen.findByRole('button', { name: /Cumpleaños/ }))
  fireEvent.change(await screen.findByLabelText('Versión del cálculo'), { target: { value: '1' } })
  expect(await screen.findByRole('heading', { name: 'Resultado de la versión 1' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Generar lista de compra' }))
  expect(await screen.findByRole('heading', { name: 'Compras del local' })).toBeVisible()
  expect(await screen.findByText('Total estimado conocido: ARS 0.00')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Descargar CSV' })).toBeVisible()
  await waitFor(() => expect(fetch.mock.calls.filter(([path, opts]) => path.endsWith('/purchase-lists') &&
    opts.method === 'POST')).toHaveLength(1))
})

it('descarga el PDF autorizado desde el detalle de compras', async () => {
  const list = { ...activeList, estado: 'cerrada', items: [ownerItem], moneda: 'ARS',
    total_estimado_conocido: '0.00', lineas_sin_precio: 0 }
  const pdf = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
  const createObjectURL = vi.fn(() => 'blob:lista-compra')
  const revokeObjectURL = vi.fn()
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = createObjectURL
    static revokeObjectURL = revokeObjectURL
  })
  const download = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
    expect(this.download).toBe('lista-compra-1.pdf')
    expect(this.href).toBe('blob:lista-compra')
  })
  mockApi({
    'GET /invitations': () => response({ invitations: [] }),
    'GET /purchase-lists': () => response({ listas: [list] }),
    'GET /purchase-lists/1': () => response({ lista: list }),
    'GET /purchase-lists/1/receipts': () => response({ recepciones: [] }),
    'GET /purchase-lists/1/export?format=pdf': (_, headers) => {
      expect(headers.Accept).toBe('application/pdf')
      return { ok: true, status: 200, blob: async () => pdf }
    },
  })
  open('dueno', 'Compras')
  fireEvent.click(await screen.findByRole('button', { name: /Barra del sábado/ }))
  fireEvent.click(await screen.findByRole('button', { name: 'Descargar PDF' }))
  await waitFor(() => expect(download).toHaveBeenCalledTimes(1))
  expect(createObjectURL).toHaveBeenCalledWith(pdf)
  await waitFor(() => expect(revokeObjectURL).toHaveBeenCalledWith('blob:lista-compra'))
})

it('permite añadir una presentación manual y activar el borrador guardado', async () => {
  let list = { ...activeList, estado: 'borrador', revision: 1, moneda: 'ARS',
    total_estimado_conocido: '0.00', lineas_sin_precio: 0, items: [] }
  mockApi({
    'GET /invitations': () => response({ invitations: [] }),
    'GET /purchase-lists': () => response({ listas: [] }),
    'POST /purchase-lists': (body) => {
      expect(body).toEqual({ tipo: 'reposicion' })
      return response({ lista: list }, 201)
    },
    'GET /purchase-lists/1': () => response({ lista: list }),
    'GET /purchase-lists/1/receipts': () => response({ recepciones: [] }),
    'GET /catalog': () => response({ bebidas: [{ id: '4', nombre: 'Agua' }],
      presentaciones: [{ id: '8', bebida_id: '4', envase: 'Botella', volumen_ml: 500 }] }),
    'PATCH /purchase-lists/1': (body) => {
      expect(body).toEqual({ revision: 1, titulo: 'Barra del sábado', items: [{ presentacion_id: '8', cantidad_planificada: '5' }] })
      list = { ...list, revision: 2, items: [{ ...ownerItem, comprado_en: null }] }
      return response({ lista: list })
    },
    'POST /purchase-lists/1/activate': (body) => {
      expect(body).toEqual({ revision: 2 })
      list = { ...list, revision: 3, estado: 'activa' }
      return response({ lista: list })
    },
  })
  open('dueno', 'Compras')
  fireEvent.click(await screen.findByRole('button', { name: 'Generar lista de reposición' }))
  expect(await screen.findByLabelText('Presentación adicional')).toBeVisible()
  fill('Presentación adicional', '8')
  fill('Cantidad adicional', '5')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar borrador' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Activar lista' })).toBeEnabled())
  fireEvent.click(screen.getByRole('button', { name: 'Activar lista' }))
  expect(await screen.findByRole('button', { name: 'Marcar comprado' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Guardar borrador' })).not.toBeInTheDocument()
})
