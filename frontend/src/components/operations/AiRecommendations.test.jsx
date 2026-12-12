import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import LocalModules from './LocalModules.jsx'
import AiRecommendations from './AiRecommendations.jsx'

const calculationPath = '/events/5/calculations/1'
const suggestionPath = calculationPath + '/ai-suggestions'
const base = [{
  bebida_id: '3', presentacion_id: '6', bebida_nombre: 'Agua', bebida_marca: '',
  envase: 'Botella', volumen_envase_ml: 500, cantidad_base: '5',
}]
const gemini = {
  id: '11', version: 1, calculo_version: 1, estado: 'lista', origen: 'gemini', modelo: 'gemini-3.5-flash-lite',
  historial_consumo_disponible: false, base, advertencias: ['Muestra de consumo ausente.'], feedback: [],
  recomendaciones: [{ bebida_id: '3', presentacion_id: '6', cantidad_envases: 6, diferencia: '1', justificacion: 'Margen moderado.' }],
}
const fallback = {
  ...gemini, id: '12', version: 2, estado: 'fallback', origen: 'clasico', motivo_fallback: 'timeout',
  recomendaciones: [], advertencias: [],
}

afterEach(() => vi.unstubAllGlobals())

function mockClient(result) {
  const history = []
  let selected = result
  const client = {
    read: vi.fn(async (path) => {
      if (path === suggestionPath) return { sugerencias: history, siguiente: null }
      if (path === suggestionPath + '/' + result.id) return { sugerencia: selected }
      throw Error('Ruta inesperada')
    }),
    write: vi.fn(async (path, body) => {
      if (path === suggestionPath) {
        history.push(result)
        return { sugerencia: result }
      }
      if (path === suggestionPath + '/' + result.id + '/feedback') {
        const response = {
          id: String(selected.feedback.length + 1), creado_en: '2026-12-12T12:00:00Z', ajustes: [], ...body,
        }
        selected = { ...selected, feedback: [...selected.feedback, response] }
        return { feedback: response }
      }
      throw Error('Ruta inesperada')
    }),
  }
  return client
}

it('genera, compara cantidades y registra aceptación, rechazo y ajuste', async () => {
  const client = mockClient(gemini)
  render(<AiRecommendations client={client} calculationPath={calculationPath} version={1} onSessionEnd={vi.fn()} />)
  expect(await screen.findByText('Todavía no hay recomendaciones para esta versión.')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Generar recomendación' }))
  expect(await screen.findByText(/Tradicional 5 envases · Gemini 6 envases · Diferencia 1/)).toBeVisible()
  expect(screen.getByText('Margen moderado.')).toBeVisible()
  expect(screen.getByRole('list', { name: 'Advertencias' })).toHaveTextContent('Muestra de consumo ausente.')
  expect(client.write).toHaveBeenCalledWith(suggestionPath, {}, 'POST', expect.stringMatching(/^[0-9a-f-]{36}$/))
  fireEvent.click(screen.getByRole('button', { name: 'Aceptar recomendación' }))
  expect(await screen.findByText(/Aceptada ·/)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Rechazar recomendación' }))
  expect(await screen.findByText(/Rechazada ·/)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Ajustar recomendación' }))
  fireEvent.change(screen.getByLabelText(/Envases para Agua/), { target: { value: '4' } })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar ajuste como feedback' }))
  expect(await screen.findByText(/Botella 500 ml · 4 envases/)).toBeVisible()
  expect(client.write).toHaveBeenLastCalledWith(suggestionPath + '/11/feedback', {
    accion: 'ajustar', ajustes: [{ bebida_id: '3', cantidad_envases: 4 }],
  })
  expect(screen.getByText(/Tradicional 5 envases · Gemini 6 envases/)).toBeVisible()
})

it('identifica el fallback y conserva las cantidades clásicas sin atribuirlas a Gemini', async () => {
  const client = mockClient(fallback)
  render(<AiRecommendations client={client} calculationPath={calculationPath} version={1} onSessionEnd={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Generar recomendación' }))
  expect(await screen.findByRole('heading', { name: 'Cálculo tradicional · versión de cálculo 1' })).toBeVisible()
  expect(screen.getByText(/Gemini tardó demasiado en responder/)).toBeVisible()
  expect(screen.getByText('Tradicional 5 envases')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Aceptar recomendación' })).not.toBeInTheDocument()
})

function mockEvents() {
  const event = {
    id: '5', nombre: 'Fiesta', estado: 'calculado', fecha: '2026-12-12T12:00:00Z',
    adultos: 8, duracion_minutos: 120, version_vigente: 2,
  }
  const calculation = {
    unidades_totales: 20, parametros: { adultos: 8, duracion_minutos: 120, consumo: 'normal' }, necesidades: [],
  }
  const routes = {
    '/invitations': { invitations: [] }, '/catalog': { bebidas: [], presentaciones: [] },
    '/events': { eventos: [event] }, '/events/5': { evento: event },
    '/events/5/calculations': { versiones: [{ version: 2 }, { version: 1 }] },
    '/events/5/calculations/1': { calculo: calculation }, '/events/5/calculations/2': { calculo: calculation },
    '/events/5/calculations/1/ai-suggestions': { sugerencias: [gemini], siguiente: null },
    '/events/5/calculations/1/ai-suggestions/11': { sugerencia: gemini },
    '/events/5/calculations/2/ai-suggestions': { sugerencias: [], siguiente: null },
  }
  const fetch = vi.fn(async (path) => {
    const result = routes[path.slice('/api/locals/7'.length)]
    if (!result) throw Error('Ruta inesperada')
    return { status: 200, ok: true, json: async () => result }
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

async function openEvents(role) {
  render(<LocalModules local={{ id: '7', rol: role }} onSessionEnd={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Eventos' }))
  fireEvent.click(await screen.findByRole('button', { name: /Fiesta/ }))
}

it('separa el panel y sus resultados al cambiar la versión del evento', async () => {
  mockEvents()
  await openEvents('dueno')
  const select = await screen.findByLabelText('Versión del cálculo')
  fireEvent.change(select, { target: { value: '1' } })
  expect(await screen.findByRole('heading', { name: 'Resultado de la versión 1' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Recomendaciones de Gemini' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Recomendación 1 · Gemini' }))
  expect(await screen.findByText('Margen moderado.')).toBeVisible()
  fireEvent.change(select, { target: { value: '2' } })
  expect(await screen.findByRole('heading', { name: 'Resultado de la versión 2' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Recomendaciones de Gemini' }))
  expect(await screen.findByRole('heading', { name: 'Recomendaciones · versión 2' })).toBeVisible()
  expect(screen.queryByText('Margen moderado.')).not.toBeInTheDocument()
})

it('el encargado conserva el cálculo tradicional sin pedir historial de IA', async () => {
  const fetch = mockEvents()
  await openEvents('encargado')
  expect(await screen.findByRole('heading', { name: 'Resultado de la versión 2' })).toBeVisible()
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Recomendaciones de Gemini' })).not.toBeInTheDocument())
  expect(fetch.mock.calls.some(([path]) => path.includes('/ai-suggestions'))).toBe(false)
})
