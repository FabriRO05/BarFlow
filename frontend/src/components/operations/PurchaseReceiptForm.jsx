import { useRef, useState } from 'react'

export default function PurchaseReceiptForm({ items, locations, pending, onSubmit }) {
  const nextRow = useRef(1)
  const [rows, setRows] = useState([0])

  function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const lines = rows.map((id) => ({
      item_lista_id: fields.get('item-' + id), ubicacion_id: fields.get('place-' + id),
      cantidad: fields.get('quantity-' + id),
    }))
    lines.sort((first, second) => first.item_lista_id.localeCompare(second.item_lista_id) ||
      first.ubicacion_id.localeCompare(second.ubicacion_id))
    onSubmit(lines, () => setRows([nextRow.current++]))
  }

  if (!locations.length) return <p>Creá una ubicación en Inventario antes de recibir mercadería.</p>

  return (
    <form className="workspace-form" onSubmit={submit}>
      <h4>Confirmar recepción física</h4>
      <fieldset disabled={pending}>
        {rows.map((id, index) => (
          <div className="operation-group" key={id}>
            <label className="operation-field">Ítem recibido {index + 1}
              <select name={'item-' + id} required defaultValue="">
                <option value="">Seleccioná un ítem comprado</option>
                {items.map((row) => <option key={row.id} value={row.id}>{row.label} ({row.cantidad_pendiente} pendientes)</option>)}
              </select>
            </label>
            <label className="operation-field">Ubicación de destino {index + 1}
              <select name={'place-' + id} required defaultValue="">
                <option value="">Seleccioná una ubicación</option>
                {locations.map((row) => <option key={row.id} value={row.id}>{row.nombre}</option>)}
              </select>
            </label>
            <label className="operation-field">Cantidad recibida {index + 1}
              <input name={'quantity-' + id} type="number" min="1" max="4294967295" step="1" required />
            </label>
            {rows.length > 1 && <button type="button" className="button-secondary"
              onClick={() => setRows(rows.filter((row) => row !== id))}>Quitar línea {index + 1}</button>}
          </div>
        ))}
        <div className="operation-actions">
          <button type="button" className="button-secondary" disabled={rows.length >= 200}
            onClick={() => setRows([...rows, nextRow.current++])}>Agregar línea de recepción</button>
          <button type="submit">Confirmar recepción</button>
        </div>
      </fieldset>
    </form>
  )
}
