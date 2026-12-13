import { useEffect, useState } from 'react'
import { errorMessage } from '../../api.js'

const initialCounts = [
  { key: 'catalog', label: 'Catálogo', icon: '◈' },
  { key: 'locations', label: 'Ubicaciones', icon: '⌖' },
  { key: 'events', label: 'Eventos', icon: '◷' },
  { key: 'purchases', label: 'Listas de compra', icon: '▤' },
]

export default function Dashboard({ client, local, onSessionEnd, onNavigate }) {
  const [summary, setSummary] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      setSummary(null)
      setError('')
      try {
        const [catalog, locations, events, purchases] = await Promise.all([
          client.catalog(controller.signal),
          client.read('/locations', controller.signal),
          client.read('/events', controller.signal),
          client.read('/purchase-lists', controller.signal),
        ])
        if (controller.signal.aborted) return
        const presentations = catalog.presentaciones.length
        setSummary({
          catalog: `${catalog.bebidas.length} bebidas · ${presentations} ${presentations === 1 ? 'presentación' : 'presentaciones'}`,
          locations: String(locations.ubicaciones.length),
          events: String(events.eventos.length),
          purchases: String(purchases.listas.length),
        })
      } catch (failure) {
        if (controller.signal.aborted) return
        if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
        else setError(errorMessage(failure))
      }
    }
    load()
    return () => controller.abort()
  }, [client, onSessionEnd, attempt])

  const shortcuts = [
    ['catalog', 'Catálogo', 'Administrá bebidas y presentaciones.'],
    ['stock', 'Inventario', 'Revisá existencias, ubicaciones y movimientos.'],
    ['events', 'Eventos y cálculos', 'Planificá necesidades para tus eventos.'],
    ['purchasing', local.rol === 'dueno' ? 'Compras' : 'Recepciones', 'Seguí listas y recepciones.'],
  ]

  return (
    <section className="dashboard" aria-labelledby="dashboard-title">
      <div className="welcome-card">
        <div>
          <p className="section-kicker">ESPACIO DE TRABAJO</p>
          <h2 id="dashboard-title">Bienvenido a {local.nombre}</h2>
          <p>Tu operación, organizada en un solo lugar.</p>
        </div>
        <div className="welcome-decoration" aria-hidden="true">B</div>
      </div>

      <div className="dashboard-section-heading">
        <div><p className="section-kicker">RESUMEN</p><h3>Estado del local</h3></div>
        {summary && <button type="button" className="button-secondary refresh-summary"
          onClick={() => setAttempt((value) => value + 1)}>Actualizar</button>}
      </div>
      {error && <p className="inline-error" role="alert">{error} <button type="button" className="button-secondary"
        onClick={() => setAttempt((value) => value + 1)}>Reintentar</button></p>}
      {!summary && !error && <p role="status" className="loading-summary">Cargando resumen del local…</p>}
      <div className="metric-grid" aria-label="Resumen del local">
        {initialCounts.map(({ key, label, icon }) => (
          <article className="metric-card" key={key}>
            <div className="metric-icon" aria-hidden="true">{icon}</div>
            <p>{label}</p>
            <strong>{summary?.[key] ?? (error ? 'No disponible' : '—')}</strong>
          </article>
        ))}
      </div>

      <div className="dashboard-section-heading shortcuts-heading">
        <div><p className="section-kicker">ACCESOS RÁPIDOS</p><h3>Continuá trabajando</h3></div>
      </div>
      <div className="shortcut-grid">
        {shortcuts.map(([id, label, description]) => (
          <button type="button" className="shortcut-card" key={id} onClick={() => onNavigate(id)}>
            <span>{label}</span><small>{description}</small><span className="shortcut-arrow" aria-hidden="true">→</span>
          </button>
        ))}
      </div>
      {error && <p className="dashboard-note">Podés seguir usando los módulos; el resumen volverá a cargar cuando esté disponible.</p>}
    </section>
  )
}
