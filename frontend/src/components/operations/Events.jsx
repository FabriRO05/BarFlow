import { useCallback, useId, useRef, useState } from 'react'
import AiRecommendations from './AiRecommendations.jsx'
import OperationForm from './OperationForm.jsx'
import useOperationData from './useOperationData.js'
import usePurchaseWrite from './usePurchaseWrite.js'

const eventFields = [
  { name: 'nombre', label: 'Nombre del evento', maxLength: 150 },
  { name: 'tipo', label: 'Tipo de evento', maxLength: 80 },
  { name: 'fecha', label: 'Fecha y hora local', type: 'datetime-local' },
  { name: 'adultos', label: 'Cantidad de adultos', type: 'integer', min: 1 },
  { name: 'duracion_minutos', label: 'Duración (minutos)', type: 'integer', min: 1 },
  { name: 'consumo', label: 'Consumo', options: [['conservador', 'Conservador'], ['normal', 'Normal'], ['generoso', 'Generoso']] },
]
const statuses = { borrador: 'Borrador', calculado: 'Calculado' }

function localDate(value) {
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

function Distribution({ catalog, pending, onConfirm }) {
  const id = useId()
  const next = useRef(2)
  const [rows, setRows] = useState([{ key: 1, bebida: '', presentacion_id: '', porcentaje: '100' }])

  function change(key, patch) {
    setRows((previous) => previous.map((row) => row.key === key ? { ...row, ...patch } : row))
  }

  function submit(event) {
    event.preventDefault()
    onConfirm(rows.map(({ presentacion_id, porcentaje }) => ({ presentacion_id, porcentaje, modo_servicio: 'porcion' })))
  }

  if (!catalog.presentaciones.length) return <p>Agregá una presentación en el catálogo para calcular.</p>

  return (
    <form className="workspace-form distribution-form" onSubmit={submit}>
      <fieldset disabled={pending}>
        <legend>Configurá el cálculo</legend>
        <p>Asigná el 100 % entre las bebidas y elegí una presentación por bebida. El cálculo usa el volumen de servicio del catálogo.</p>
        {rows.map((row, index) => (
          <div key={row.key} className="operation-group">
            <div className="operation-field">
              <label htmlFor={id + 'drink' + row.key}>Bebida {index + 1}</label>
              <select id={id + 'drink' + row.key} value={row.bebida} required
                onChange={(event) => change(row.key, { bebida: event.target.value, presentacion_id: '' })}>
                <option value="">Elegí una bebida</option>
                {catalog.bebidas.filter((drink) => catalog.presentaciones.some((item) => item.bebida_id === drink.id))
                  .map((drink) => (
                    <option key={drink.id} value={drink.id}
                      disabled={rows.some((other) => other.key !== row.key && other.bebida === drink.id)}>
                      {[drink.nombre, drink.marca].filter(Boolean).join(' · ')}
                    </option>
                  ))}
              </select>
            </div>
            <div className="operation-field">
              <label htmlFor={id + 'format' + row.key}>Presentación {index + 1}</label>
              <select id={id + 'format' + row.key} value={row.presentacion_id} required
                onChange={(event) => change(row.key, { presentacion_id: event.target.value })}>
                <option value="">Elegí una presentación</option>
                {catalog.presentaciones.filter((item) => item.bebida_id === row.bebida).map((item) => (
                  <option key={item.id} value={item.id}>{item.envase} · {item.volumen_ml} ml</option>
                ))}
              </select>
            </div>
            <div className="operation-field">
              <label htmlFor={id + 'percent' + row.key}>Porcentaje {index + 1}</label>
              <input id={id + 'percent' + row.key} type="number" min="0" max="100" step="0.01" required
                value={row.porcentaje} onChange={(event) => change(row.key, { porcentaje: event.target.value })} />
            </div>
            {rows.length > 1 && <button type="button" className="button-secondary"
              onClick={() => setRows((previous) => previous.filter((item) => item.key !== row.key))}>Quitar bebida {index + 1}</button>}
          </div>
        ))}
        <div className="operation-actions">
          <button type="button" className="button-secondary"
            disabled={rows.length >= Math.min(60, new Set(catalog.presentaciones.map((item) => item.bebida_id)).size)}
            onClick={() => {
              const key = next.current++
              setRows((previous) => [...previous, { key, bebida: '', presentacion_id: '', porcentaje: '' }])
            }}>Agregar bebida al cálculo</button>
          <button type="submit">Confirmar cálculo</button>
        </div>
      </fieldset>
    </form>
  )
}

function Result({ client, eventId, version, owner, canAdjust, onChanged, onSessionEnd, onPurchaseCreated }) {
  const [showRecommendations, setShowRecommendations] = useState(false)
  const createPurchase = usePurchaseWrite(client)
  const path = '/events/' + eventId + '/calculations/' + version
  const load = useCallback((signal) => client.read(path, signal), [client, path])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  const rows = data?.calculo.necesidades

  function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const updates = rows.map((row) => ({
      presentacion_id: row.presentacion_id, cantidad: fields.get(row.presentacion_id) || null,
    })).filter((row, index) => row.cantidad !== rows[index].ajustada)
    if (!updates.length) return
    run(async () => {
      await client.write(path + '/adjustments', { ajustes: updates })
      onChanged()
    })
  }

  return (
    <>
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Actualizar resultado</button></p>}
      {!data && !error && <p role="status">Cargando resultado…</p>}
      {data && (
        <>
          <h4>Resultado de la versión {version}</h4>
          {owner && <button type="button" disabled={pending} onClick={() => run(async () => {
            const { lista } = await createPurchase('/purchase-lists', { tipo: 'evento', evento_id: eventId, version })
            onPurchaseCreated(lista.id)
          })}>Generar lista de compra</button>}
          <p>{data.calculo.unidades_totales} unidades · {data.calculo.parametros.adultos} adultos · {data.calculo.parametros.duracion_minutos} minutos · {data.calculo.parametros.consumo}</p>
          <form className="workspace-form distribution-form" onSubmit={submit}>
            <fieldset disabled={pending}>
              {rows.map((row) => (
                <div className="operation-group" key={row.presentacion_id}>
                  <strong>{row.bebida_nombre} {row.bebida_marca} · {row.envase} {row.volumen_envase_ml} ml</strong>
                  <p>{row.porcentaje} % · {row.unidades} porciones · {row.volumen_total_ml} ml</p>
                  <p>Envases estimados {row.estimada} · Ajustados {row.ajustada ?? '—'} · Stock actual {row.stock} · Faltan {row.faltante}</p>
                  {canAdjust && <label className="operation-field">
                    Ajuste de envases para {row.bebida_nombre}
                    <input name={row.presentacion_id} defaultValue={row.ajustada ?? ''} inputMode="numeric"
                      pattern="[0-9]{1,20}" placeholder={'Estimado: ' + row.estimada} />
                  </label>}
                </div>
              ))}
              {canAdjust && <button type="submit">Guardar ajustes como nueva versión</button>}
            </fieldset>
          </form>
          {owner && (
            <>
              <button type="button" className="button-secondary" aria-expanded={showRecommendations}
                onClick={() => setShowRecommendations(!showRecommendations)}>Recomendaciones de Gemini</button>
              {showRecommendations && <AiRecommendations client={client} calculationPath={path} version={version}
                onSessionEnd={onSessionEnd} />}
            </>
          )}
        </>
      )}
    </>
  )
}

function EventDetail({ client, eventId, owner, onSessionEnd, refreshEvents, onPurchaseCreated }) {
  const path = '/events/' + eventId
  const versionsPath = path + '/calculations'
  const [editing, setEditing] = useState(false)
  const [selected, setSelected] = useState(null)
  const load = useCallback(async (signal) => {
    const [event, history, catalog] = await Promise.all([
      client.read(path, signal), client.read(versionsPath, signal), owner ? client.catalog(signal) : null,
    ])
    return { ...event, ...history, catalog }
  }, [client, owner, path, versionsPath])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  const current = data?.evento.version_vigente
  const shown = selected ?? current

  function changed() {
    setSelected(null)
    refresh()
    refreshEvents()
  }

  return (
    <article className="event-detail">
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Actualizar evento</button></p>}
      {!data && !error && <p role="status">Cargando evento…</p>}
      {data && (
        <>
          <h3>{data.evento.nombre}</h3>
          <p>{statuses[data.evento.estado]} · {data.evento.tipo} · {new Date(data.evento.fecha).toLocaleString('es-AR')}</p>
          <p>{data.evento.adultos} adultos · {data.evento.duracion_minutos} minutos · {data.evento.consumo}</p>
          {owner && (
            <>
              <button type="button" disabled={pending} onClick={() => setEditing(!editing)}>{editing ? 'Cancelar edición' : 'Editar evento'}</button>
              {editing && <OperationForm fields={eventFields}
                values={{ ...data.evento, fecha: localDate(data.evento.fecha) }}
                label="Guardar evento" pending={pending} onSubmit={(payload) => run(async () => {
                  await client.save('events', payload, eventId)
                  setEditing(false)
                  refreshEvents()
                })} />}
              <Distribution catalog={data.catalog} pending={pending} onConfirm={(distribucion) => run(async () => {
                const { calculo } = await client.write(versionsPath, { distribucion })
                setSelected(calculo.version)
                refreshEvents()
              })} />
            </>
          )}
          <h4>Historial de versiones</h4>
          {!data.versiones.length && <p>Todavía no hay cálculos confirmados.</p>}
          {data.versiones.length > 0 && (
            <div className="operation-field">
              <label htmlFor="event-version">Versión del cálculo</label>
              <select id="event-version" value={shown} onChange={(event) => setSelected(Number(event.target.value))}>
                {data.versiones.map((row) => (
                  <option key={row.version} value={row.version}>
                    {row.version}{row.version === current ? ' · Vigente' : ''}{row.tipo === 'ajuste' ? ' · Ajuste' : ''}
                  </option>
                ))}
              </select>
            </div>
          )}
          {shown && <Result key={shown} client={client} eventId={eventId} version={shown}
            owner={owner} canAdjust={owner && shown === current} onChanged={changed} onSessionEnd={onSessionEnd}
            onPurchaseCreated={onPurchaseCreated} />}
        </>
      )}
    </article>
  )
}

export default function Events({ client, owner, onSessionEnd, onPurchaseCreated }) {
  const [editing, setEditing] = useState(false)
  const [active, setActive] = useState(null)
  const load = useCallback((signal) => client.read('/events', signal), [client])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  return (
    <section aria-labelledby="events-title">
      <h2 id="events-title">Eventos del local</h2>
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Actualizar eventos</button></p>}
      {!data && !error && <p role="status">Cargando eventos…</p>}
      {data && owner && (
        <>
          <button type="button" disabled={pending} onClick={() => setEditing(!editing)}>{editing ? 'Cancelar' : 'Nuevo evento'}</button>
          {editing && <OperationForm fields={eventFields} values={{ consumo: 'normal' }}
            label="Crear borrador" pending={pending} onSubmit={(payload) => run(async () => {
              const { evento } = await client.save('events', payload)
              setEditing(false)
              setActive(evento.id)
            })} />}
        </>
      )}
      {data?.eventos.length === 0 && <p>Todavía no hay eventos.</p>}
      <ul className="local-list" aria-label="Eventos">
        {data?.eventos.map((row) => <li key={row.id}>
          <button className="button-secondary local-option" type="button" aria-pressed={active === row.id}
            onClick={() => setActive(row.id)}>{row.nombre}<small>{statuses[row.estado]}</small></button>
        </li>)}
      </ul>
      {active && <EventDetail key={active} client={client} eventId={active} owner={owner}
        onSessionEnd={onSessionEnd} refreshEvents={refresh} onPurchaseCreated={onPurchaseCreated} />}
    </section>
  )
}
