import { useCallback, useState } from 'react'
import OperationForm from './OperationForm.jsx'
import useOperationData from './useOperationData.js'

export default function Inventory({ client, onSessionEnd }) {
  const [filter, setFilter] = useState('')
  const [editor, setEditor] = useState(null)
  const load = useCallback(async (signal) => {
    const [catalog, locations, stock, movements] = await Promise.all([
      client.catalog(signal), client.read('/locations', signal), client.read('/stock', signal), client.read('/movements', signal),
    ])
    return { ...catalog, ...locations, ...stock, ...movements }
  }, [client])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  const drinks = new Map(data?.bebidas.map((row) => [row.id, row]))
  const labels = Object.fromEntries((data?.presentaciones ?? []).map((row) => {
    const drink = drinks.get(row.bebida_id)
    return [row.id, [drink?.nombre, drink?.marca, row.envase + ' ' + row.volumen_ml + ' ml'].filter(Boolean).join(' · ')]
  }))
  const locations = Object.fromEntries((data?.ubicaciones ?? []).map((row) => [row.id, row.nombre]))
  const availableBeverages = new Set(data?.presentaciones.map((row) => row.bebida_id))
  const canRegister = availableBeverages.size > 0 && Boolean(data?.ubicaciones.length)
  const dimensional = [
    { name: 'presentacion_id', label: 'Presentación para el inventario', options: Object.entries(labels) },
    { name: 'ubicacion_id', label: 'Ubicación para el inventario', options: Object.entries(locations) },
  ]
  const byLocation = (row) => !filter || row.ubicacion_id === filter

  function submit(payload) {
    run(async () => {
      if (editor.kind === 'location') await client.save('locations', payload, editor.row?.id)
      if (editor.kind === 'minimum') await client.write('/stock/minimum', payload, 'PUT')
      if (editor.kind === 'movement') await client.write('/movements', payload)
      setEditor(null)
    })
  }

  return (
    <section aria-labelledby="inventory-title">
      <h2 id="inventory-title">Ubicaciones e inventario</h2>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p role="status">Cargando inventario…</p>}
      {error && <button type="button" onClick={refresh}>Actualizar inventario</button>}
      {data && (
        <>
          <div className="operation-actions">
            <button type="button" disabled={pending} onClick={() => setEditor({ kind: 'location' })}>Nueva ubicación</button>
            <button type="button" disabled={pending || !canRegister}
              onClick={() => setEditor({ kind: 'movement' })}>Registrar movimiento</button>
            <button type="button" disabled={pending || !canRegister}
              onClick={() => setEditor({ kind: 'minimum' })}>Configurar mínimo</button>
          </div>
          {(availableBeverages.size === 0 || data.bebidas.some((drink) => !availableBeverages.has(drink.id))) && (
            <p>Para registrar un movimiento de una bebida, primero tiene que tener una presentación en Catálogo.</p>
          )}
          {data.ubicaciones.length === 0 && <p>Creá una ubicación antes de registrar un movimiento.</p>}
          <ul aria-label="Ubicaciones">
            {data.ubicaciones.map((row) => (
              <li key={row.id}>{row.nombre}{' '}
                <button className="button-secondary" type="button" disabled={pending}
                  onClick={() => setEditor({ kind: 'location', row })}>Editar ubicación</button>
              </li>
            ))}
          </ul>
          {editor && (
            <>
              <OperationForm key={editor.kind + (editor.row?.id ?? '-new')}
                label={editor.kind === 'movement' ? 'Confirmar movimiento' : 'Guardar'}
                values={editor.row} pending={pending} onSubmit={submit}
                fields={editor.kind === 'location' ? [{ name: 'nombre', label: 'Nombre de la ubicación', maxLength: 100 }] :
                  [...dimensional, ...(editor.kind === 'minimum'
                    ? [{ name: 'minimo', label: 'Mínimo de envases', type: 'integer', min: 0 }]
                    : [
                      { name: 'tipo', label: 'Tipo de movimiento', options: [['entrada', 'Entrada'], ['salida', 'Salida'], ['ajuste', 'Ajuste']] },
                      { name: 'cantidad', label: 'Cantidad de envases (ajuste con signo)', type: 'integer' },
                      { name: 'motivo', label: 'Motivo', maxLength: 255 },
                    ])]} />
              <button className="button-secondary" type="button" disabled={pending} onClick={() => setEditor(null)}>Cancelar</button>
            </>
          )}
          <div className="operation-field">
            <label htmlFor="inventory-location">Filtrar por ubicación</label>
            <select id="inventory-location" value={filter} onChange={(event) => setFilter(event.target.value)}>
              <option value="">Todas las ubicaciones</option>
              {data.ubicaciones.map((row) => <option key={row.id} value={row.id}>{row.nombre}</option>)}
            </select>
          </div>
          <h3>Existencias</h3>
          {data.existencias.filter(byLocation).length === 0 && <p>Sin existencias registradas para esta selección.</p>}
          <ul>
            {data.existencias.filter(byLocation).map((row) => (
              <li key={row.id}>
                {labels[row.presentacion_id]} · {locations[row.ubicacion_id]} · {row.cantidad} envases · mínimo {row.minimo}
                {row.alerta && <> · <strong className="stock-alert">Stock bajo</strong></>}
              </li>
            ))}
          </ul>
          <h3>Historial de movimientos</h3>
          {data.movimientos.filter(byLocation).length === 0 && <p>Sin movimientos para esta selección.</p>}
          <ul>
            {data.movimientos.filter(byLocation).map((row) => (
              <li key={row.id}>
                <time dateTime={row.creado_en}>{new Date(row.creado_en).toLocaleString('es-AR')}</time>
                {' · '}{labels[row.presentacion_id]} · {locations[row.ubicacion_id]} · {row.tipo} ({row.delta > 0 ? '+' : ''}{row.delta})
                {' · '}{row.anterior} → {row.resultante} · {row.motivo} · usuario {row.usuario_id}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
