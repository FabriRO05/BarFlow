import { useMemo, useState } from 'react'
import { localOperations } from '../../api.js'
import LocalInvitations from '../LocalInvitations.jsx'
import Catalog from './Catalog.jsx'
import Dashboard from './Dashboard.jsx'
import Events from './Events.jsx'
import Inventory from './Inventory.jsx'
import Purchasing from './Purchasing.jsx'

const labels = { catalog: 'Catálogo', stock: 'Inventario', events: 'Eventos', invitations: 'Invitaciones' }

export default function LocalModules({ local, onSessionEnd, section, onSectionChange }) {
  const owner = local.rol === 'dueno'
  const [internalSection, setInternalSection] = useState(owner ? 'invitations' : null)
  const [purchaseId, setPurchaseId] = useState(null)
  const client = useMemo(() => localOperations(local.id), [local.id])
  const controlled = section !== undefined
  const activeSection = controlled ? section : internalSection
  const selectSection = controlled ? onSectionChange : setInternalSection
  const entries = Object.entries(labels).filter(([key]) => owner || key !== 'invitations')
  entries.unshift(['dashboard', 'Dashboard'])
  entries.push(['purchasing', owner ? 'Compras' : 'Recepciones'])
  const props = { client, owner, onSessionEnd }
  return (
    <>
      {!controlled && <nav className="operation-actions module-tabs" aria-label="Secciones del local">
        {entries.map(([key, name]) => (
          <button key={key} type="button" className={activeSection === key ? '' : 'button-secondary'}
            aria-current={activeSection === key ? 'page' : undefined} aria-pressed={activeSection === key}
            onClick={() => selectSection(key)}>{name}</button>
        ))}
      </nav>}
      {activeSection === 'dashboard' && <Dashboard client={client} local={local} onSessionEnd={onSessionEnd}
        onNavigate={selectSection} />}
      {activeSection === 'invitations' && owner && <LocalInvitations localId={local.id} onSessionEnd={onSessionEnd} />}
      {activeSection === 'catalog' && <Catalog {...props} />}
      {activeSection === 'stock' && <Inventory {...props} />}
      {activeSection === 'events' && <Events {...props} onPurchaseCreated={(id) => {
        setPurchaseId(id)
        selectSection('purchasing')
      }} />}
      {activeSection === 'purchasing' && <Purchasing {...props} initialId={purchaseId} />}
    </>
  )
}
