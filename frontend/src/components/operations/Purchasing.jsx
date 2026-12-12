import { useCallback, useState } from 'react'
import PurchaseListDetail, { purchaseStates } from './PurchaseListDetail.jsx'
import useOperationData from './useOperationData.js'
import usePurchaseWrite from './usePurchaseWrite.js'


export default function Purchasing({ client, owner, initialId, onSessionEnd }) {
  const [selected, setSelected] = useState(initialId ?? null)
  const load = useCallback((signal) => client.read('/purchase-lists', signal), [client])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  const create = usePurchaseWrite(client)
  const heading = owner ? 'Compras del local' : 'Recepciones del local'
  return (
    <section aria-labelledby="purchasing-title">
      <h2 id="purchasing-title">{heading}</h2>
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Actualizar listas</button></p>}
      {!data && !error && <p role="status">Cargando listas…</p>}
      {owner && data && (
        <button type="button" disabled={pending} onClick={() => run(async () => {
          const { lista } = await create('/purchase-lists', { tipo: 'reposicion' })
          setSelected(lista.id)
        })}>Generar lista de reposición</button>
      )}
      {data?.listas.length === 0 && <p>{owner ? 'Todavía no hay listas de compra.' : 'Todavía no hay compras para recibir.'}</p>}
      <ul className="local-list" aria-label="Listas de compra">
        {data?.listas.map((row) => (
          <li key={row.id}>
            <button type="button" className="button-secondary local-option" aria-pressed={selected === row.id}
              onClick={() => setSelected(row.id)}>{row.titulo}<small>{purchaseStates[row.estado]}</small></button>
          </li>
        ))}
      </ul>
      {selected && <PurchaseListDetail key={selected} {...{ client, owner, onSessionEnd }} listId={selected} onChanged={refresh} />}
    </section>
  )
}
