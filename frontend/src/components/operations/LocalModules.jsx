import { useMemo, useState } from 'react'
import { localOperations } from '../../api.js'
import LocalInvitations from '../LocalInvitations.jsx'
import Catalog from './Catalog.jsx'
import Events from './Events.jsx'
import Inventory from './Inventory.jsx'
import Purchasing from './Purchasing.jsx'

const labels = { catalog: 'Catálogo', stock: 'Inventario', events: 'Eventos', invitations: 'Invitaciones' }

export default function LocalModules({ local, onSessionEnd }) {
  const owner = local.rol === 'dueno'
  const [section, setSection] = useState(owner ? 'invitations' : null)
  const [purchaseId, setPurchaseId] = useState(null)
  const client = useMemo(() => localOperations(local.id), [local.id])
  const entries = Object.entries(labels).filter(([key]) => owner || key !== 'invitations')
  entries.push(['purchasing', owner ? 'Compras' : 'Recepciones'])
  const props = { client, owner, onSessionEnd }
  return (
    <>
      <nav className="operation-actions" aria-label="Secciones del local">
        {entries.map(([key, name]) => (
          <button key={key} type="button" className={section === key ? '' : 'button-secondary'}
            aria-pressed={section === key} onClick={() => setSection(key)}>{name}</button>
        ))}
      </nav>
      {section === 'invitations' && owner && <LocalInvitations localId={local.id} onSessionEnd={onSessionEnd} />}
      {section === 'catalog' && <Catalog {...props} />}
      {section === 'stock' && <Inventory {...props} />}
      {section === 'events' && <Events {...props} onPurchaseCreated={(id) => {
        setPurchaseId(id)
        setSection('purchasing')
      }} />}
      {section === 'purchasing' && <Purchasing {...props} initialId={purchaseId} />}
    </>
  )
}
