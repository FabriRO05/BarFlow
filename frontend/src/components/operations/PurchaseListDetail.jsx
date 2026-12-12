import { useCallback } from 'react'
import PurchaseReceiptForm from './PurchaseReceiptForm.jsx'
import useOperationData from './useOperationData.js'
import usePurchaseWrite from './usePurchaseWrite.js'

export const purchaseStates = { borrador: 'Borrador', activa: 'Activa', cerrada: 'Cerrada', cancelada: 'Cancelada' }

function presentationLabel(row) {
  return [row.bebida_nombre, row.bebida_marca, '·', row.envase, row.volumen_envase_ml, 'ml'].filter(Boolean).join(' ')
}

function Draft({ catalog, list, pending, onSave }) {
  const seen = new Set(list.items.map((row) => row.presentacion_id))
  const beverages = new Map(catalog?.bebidas.map((row) => [row.id, row.nombre]))
  const choices = catalog?.presentaciones.filter((row) => !seen.has(row.id)) ?? []

  function submit(event) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const items = list.items.map((row) => ({
      presentacion_id: row.presentacion_id, cantidad_planificada: values.get(row.id),
    })).filter((row, index) => row.cantidad_planificada !== list.items[index].cantidad_planificada)
    if (values.get('manual')) {
      items.push({ presentacion_id: values.get('manual'), cantidad_planificada: values.get('cantidad_manual') })
    }
    const titulo = values.get('titulo').trim()
    if (items.length || titulo !== list.titulo) onSave({ revision: list.revision, titulo, items })
  }

  return (
    <form className="workspace-form" onSubmit={submit}>
      <fieldset disabled={pending}>
        <label className="operation-field">Título <input name="titulo" maxLength={150} required defaultValue={list.titulo} /></label>
        {list.items.map((row) => (
          <label className="operation-field" key={row.id}>Cantidad planificada para {presentationLabel(row)}
            <input name={row.id} inputMode="numeric" pattern="[0-9]{1,20}" required defaultValue={row.cantidad_planificada} />
          </label>
        ))}
        {choices.length > 0 && (
          <div className="operation-group">
            <label className="operation-field">Presentación adicional
              <select name="manual" defaultValue="">
                <option value="">Seleccioná una presentación</option>
                {choices.map((row) => <option key={row.id} value={row.id}>
                  {presentationLabel({ ...row, bebida_nombre: beverages.get(row.bebida_id), volumen_envase_ml: row.volumen_ml })}
                </option>)}
              </select>
            </label>
            <label className="operation-field">Cantidad adicional
              <input name="cantidad_manual" inputMode="numeric" pattern="[0-9]{1,20}" defaultValue="1" required />
            </label>
          </div>
        )}
        <button type="submit">Guardar borrador</button>
      </fieldset>
    </form>
  )
}

function PurchaseItem({ row, owner, active, pending, onPurchase }) {
  return (
    <li className="operation-group">
      <strong>{presentationLabel(row)}</strong>
      <p>Planificada {row.cantidad_planificada} · Recibida {row.cantidad_recibida} · Pendiente {row.cantidad_pendiente}</p>
      <p>{row.comprado_en ? 'Comprado' : 'Sin comprar'}</p>
      {owner && (
        <>
          <p>Objetivo {row.cantidad_objetivo} · Stock al generar {row.stock_observado} · Sugerida {row.cantidad_sugerida}</p>
          <p>Costo estimado unitario: {row.costo_unitario_estimado ?? 'Sin precio'} · Subtotal: {row.subtotal_estimado ?? 'Sin precio'}</p>
          {row.costo_unitario_compra != null && <p>Costo real unitario: {row.costo_unitario_compra}</p>}
          {active && !row.comprado_en && row.cantidad_planificada !== '0' && (
            <form className="workspace-form" onSubmit={(event) => {
              event.preventDefault()
              onPurchase(row.id, new FormData(event.currentTarget).get('costo'))
            }}>
              <fieldset disabled={pending}>
                <label className="operation-field">Costo real unitario (ARS, opcional)
                  <input name="costo" inputMode="decimal" pattern="[0-9]{1,12}([.][0-9]{1,2})?" />
                </label>
                <button type="submit">Marcar comprado</button>
              </fieldset>
            </form>
          )}
        </>
      )}
    </li>
  )
}

export default function PurchaseListDetail({ client, owner, listId, onSessionEnd, onChanged }) {
  const path = '/purchase-lists/' + listId
  const load = useCallback(async (signal) => {
    const { lista } = await client.read(path, signal)
    const canReceive = lista.estado === 'activa' && lista.items.some((row) => row.comprado_en && row.cantidad_pendiente !== '0')
    const [history, locations, catalog] = await Promise.all([
      client.read(path + '/receipts', signal),
      canReceive ? client.read('/locations', signal) : null,
      owner && lista.estado === 'borrador' && lista.tipo === 'reposicion' ? client.catalog(signal) : null,
    ])
    return { list: lista, history: history.recepciones, locations: locations?.ubicaciones, catalog }
  }, [client, owner, path])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  const receive = usePurchaseWrite(client)

  function write(suffix, payload, method = 'POST') {
    run(async () => {
      await client.write(path + suffix, payload, method)
      onChanged()
    })
  }

  function submitReceipt(items, clear) {
    run(async () => {
      await receive(path + '/receipts', { items })
      clear()
      onChanged()
    })
  }

  const list = data?.list
  const eligible = list?.items.filter((row) => row.comprado_en && row.cantidad_pendiente !== '0') ?? []
  const labels = new Map(list?.items.map((row) => [row.id, presentationLabel(row)]))
  return (
    <article className="event-detail">
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Actualizar lista</button></p>}
      {!list && !error && <p role="status">Cargando detalle…</p>}
      {list && (
        <>
          <h3>{list.titulo}</h3>
          <p>{purchaseStates[list.estado]}{list.version && ' · Cálculo versión ' + list.version}</p>
          {owner && (
            <>
              <p>Total estimado conocido: {list.moneda} {list.total_estimado_conocido}</p>
              {list.lineas_sin_precio > 0 && <p role="status">Líneas planificadas sin precio: {list.lineas_sin_precio}</p>}
              <div className="operation-actions">
                <button type="button" className="button-secondary" disabled={pending} onClick={() => run(
                  () => client.download(path + '/export?format=csv', 'lista-compra-' + listId + '.csv'),
                )}>Descargar CSV</button>
                <button type="button" className="button-secondary" disabled={pending} onClick={() => run(
                  () => client.download(path + '/export?format=pdf', 'lista-compra-' + listId + '.pdf', 'application/pdf'),
                )}>Descargar PDF</button>
                {list.estado === 'borrador' && (
                  <button type="button" disabled={pending || !list.items.some((row) => row.cantidad_planificada !== '0')}
                    onClick={() => write('/activate', { revision: list.revision })}>Activar lista</button>
                )}
                {['borrador', 'activa'].includes(list.estado) && !list.items.some((row) => row.comprado_en) && (
                  <button type="button" className="button-secondary" disabled={pending}
                    onClick={() => write('/cancel', {})}>Cancelar lista</button>
                )}
              </div>
              {list.estado === 'borrador' && <Draft key={list.revision} catalog={data.catalog} list={list}
                pending={pending} onSave={(payload) => write('', payload, 'PATCH')} />}
            </>
          )}
          <ul className="local-list" aria-label="Ítems de la lista">
            {list.items.map((row) => <PurchaseItem key={row.id} {...{ row, owner, pending }} active={list.estado === 'activa'}
              onPurchase={(id, costo) => write('/items/' + id + '/purchase', { costo_unitario_compra: costo || null })} />)}
          </ul>
          {list.estado === 'activa' && eligible.length > 0 && data.locations && (
            <PurchaseReceiptForm items={eligible.map((row) => ({ ...row, label: labels.get(row.id) }))}
              locations={data.locations} pending={pending} onSubmit={submitReceipt} />
          )}
          <h4>Historial de recepciones</h4>
          {data.history.length === 0 && <p>Todavía no hay recepciones confirmadas.</p>}
          {data.history.map((receipt) => (
            <div className="operation-group" key={receipt.id}>
              <p>Recepción {receipt.id} · {new Date(receipt.confirmado_en).toLocaleString('es-AR')} · Usuario {receipt.confirmado_por}</p>
              <ul>{receipt.items.map((row) => <li key={row.movimiento_stock_id}>
                {labels.get(row.item_lista_id)} · {row.cantidad} en {row.ubicacion_nombre} · Movimiento {row.movimiento_stock_id}
              </li>)}</ul>
            </div>
          ))}
        </>
      )}
    </article>
  )
}
