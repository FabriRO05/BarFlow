import { useEffect, useRef, useState } from 'react'
import OperationForm from './OperationForm.jsx'
import useOperationData from './useOperationData.js'

const beverageFields = [
  { name: 'nombre', label: 'Nombre de la bebida', maxLength: 100 },
  { name: 'marca', label: 'Marca', maxLength: 100, optional: true },
  { name: 'categoria', label: 'Categoría', maxLength: 80 },
  { name: 'grado_alcoholico', label: 'Grado alcohólico (%)', type: 'number', min: 0, max: 100, step: '0.01', optional: true },
  { name: 'servicio_ml', label: 'Volumen de servicio (ml)', type: 'integer', min: 1, optional: true },
]
const presentationFields = [
  { name: 'envase', label: 'Tipo de envase', maxLength: 80 },
  { name: 'volumen_ml', label: 'Volumen del envase (ml)', type: 'integer', min: 1 },
  { name: 'costo', label: 'Costo por envase (ARS)', type: 'number', min: 0, step: '0.01', optional: true },
]
const priceFormat = new Intl.NumberFormat('es-AR', { style: 'currency', currency: 'ARS', currencyDisplay: 'code' })

export default function Catalog({ client, owner, onSessionEnd }) {
  const { data, pending, error, run, refresh } = useOperationData(client.catalog, onSessionEnd)
  const [edit, setEdit] = useState(null)
  const editorHeading = useRef(null)

  useEffect(() => {
    if (edit) editorHeading.current?.focus()
  }, [edit])

  function save(payload) {
    run(async () => {
      await client.save(edit.kind, payload, edit.row?.id)
      setEdit(null)
    })
  }

  return (
    <section aria-labelledby="catalog-title">
      <h2 id="catalog-title">Catálogo del local</h2>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p role="status">Cargando el catálogo…</p>}
      {error && <button type="button" onClick={refresh}>Actualizar catálogo</button>}
      {data && owner && (
        <div className="operation-actions">
          <button type="button" disabled={pending} onClick={() => run(client.importCatalog)}>Copiar catálogo base</button>
          <button type="button" disabled={pending} onClick={() => setEdit({ kind: 'beverages' })}>Nueva bebida</button>
          <button type="button" disabled={pending || !data.bebidas.length}
            onClick={() => setEdit({ kind: 'presentations' })}>Nueva presentación</button>
        </div>
      )}
      {data && edit && (
        <>
          <h3 ref={editorHeading} tabIndex={-1}>
            {edit.row ? 'Editar' : 'Crear'} {edit.kind === 'beverages' ? 'bebida' : 'presentación'}
          </h3>
          <OperationForm
            key={edit.kind + (edit.row ? '-edit-' + edit.row.id : '-new-' + (edit.bebidaId ?? ''))}
            values={edit.row ?? { bebida_id: edit.bebidaId }}
            fields={edit.kind === 'beverages' ? beverageFields : [
              ...(!edit.row ? [{ name: 'bebida_id', label: 'Bebida', options: data.bebidas.map((row) =>
                [row.id, [row.nombre, row.marca].filter(Boolean).join(' · ')]) }] : []),
              ...presentationFields,
            ]}
            label="Guardar" pending={pending} onSubmit={save}
          />
          <button className="button-secondary" type="button" disabled={pending} onClick={() => setEdit(null)}>Cancelar</button>
        </>
      )}
      {data?.bebidas.length === 0 && <p>Todavía no hay bebidas en este local.</p>}
      {data?.bebidas.map((drink) => (
        <article className="active-local" key={drink.id}>
          <h3>{drink.nombre}{drink.marca && ' · ' + drink.marca}</h3>
          <p>{drink.categoria}{drink.grado_alcoholico !== null && ' · ' + drink.grado_alcoholico + ' % vol.'}</p>
          <p>{drink.servicio_ml ? drink.servicio_ml + ' ml por servicio' : 'Volumen de servicio pendiente'}</p>
          {owner && (
            <div className="operation-actions">
              <button type="button" disabled={pending} onClick={() => setEdit({ kind: 'beverages', row: drink })}>
                Editar bebida
              </button>
              <button className="button-secondary" type="button" disabled={pending}
                onClick={() => setEdit({ kind: 'presentations', bebidaId: drink.id })}>
                Agregar presentación
              </button>
            </div>
          )}
          <ul>
            {data.presentaciones.filter((row) => row.bebida_id === drink.id).map((row) => (
              <li key={row.id}>
                {row.envase} · {row.volumen_ml} ml
                {owner && (
                  <div>
                    <strong>{row.costo === null ? 'Costo sin cargar' : 'Costo por envase ' + priceFormat.format(row.costo)}</strong>{' '}
                    <button className="button-secondary" type="button" disabled={pending}
                      onClick={() => setEdit({ kind: 'presentations', row })}>Editar presentación</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </article>
      ))}
    </section>
  )
}
