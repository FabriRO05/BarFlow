import { useEffect, useRef, useState } from 'react'
import { api, errorMessage } from '../api.js'

const states = {
  pendiente: 'Pendiente', utilizada: 'Utilizada', vencida: 'Vencida', revocada: 'Revocada',
}
const dateFormat = new Intl.DateTimeFormat('es-AR', { dateStyle: 'short', timeStyle: 'short' })

export default function LocalInvitations({ localId, onSessionEnd }) {
  const [items, setItems] = useState(null)
  const [issued, setIssued] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [refresh, setRefresh] = useState(0)
  const linkInput = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    api.invitations(localId, controller.signal).then(({ invitations }) => {
      if (!controller.signal.aborted) setItems(invitations)
    }).catch((failure) => {
      if (controller.signal.aborted) return
      if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
      else setError(errorMessage(failure))
    })
    return () => controller.abort()
  }, [localId, onSessionEnd, refresh])

  async function run(action) {
    setError('')
    setNotice('')
    setPending(true)
    try {
      await action()
    } catch (failure) {
      if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
      else setError(errorMessage(failure))
    } finally {
      setPending(false)
    }
  }

  function issue() {
    run(async () => {
      const { invitation, enlace } = await api.issueInvitation(localId)
      setIssued({ id: invitation.id, enlace })
      setItems((previous) => [invitation, ...(previous ?? [])])
    })
  }

  function revoke(id) {
    run(async () => {
      const { invitation } = await api.revokeInvitation(localId, id)
      setItems((previous) => previous.map((item) => item.id === id ? invitation : item))
      setIssued((previous) => previous?.id === id ? null : previous)
    })
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(issued.enlace)
      setNotice('Enlace copiado.')
    } catch {
      linkInput.current?.focus()
      linkInput.current?.select()
      setNotice('Copiá manualmente el enlace seleccionado.')
    }
  }

  return (
    <section aria-labelledby="invitations-title">
      <h2 id="invitations-title">Invitaciones para encargados</h2>
      <button type="button" disabled={pending || items === null} onClick={issue}>Generar invitación</button>
      {' '}
      <button
        className="button-secondary" type="button" disabled={pending || (items === null && !error)}
        onClick={() => {
          setItems(null)
          setError('')
          setRefresh((attempt) => attempt + 1)
        }}
      >Actualizar invitaciones</button>
      {issued && (
        <div className="workspace-form">
          <fieldset disabled={pending}>
            <label htmlFor="invitation-link">Enlace de invitación</label>
            <input id="invitation-link" ref={linkInput} value={issued.enlace} readOnly autoComplete="off" />
            <button type="button" onClick={copy}>Copiar enlace</button>
          </fieldset>
          <small>Compartilo solo con la persona invitada. El enlace se muestra al generarlo.</small>
        </div>
      )}
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
      {items === null && !error && <p role="status">Cargando invitaciones…</p>}
      {items?.length === 0 && <p>Todavía no hay invitaciones.</p>}
      {items?.length > 0 && (
        <ul className="local-list" aria-label="Invitaciones del local">
          {items.map((item) => (
            <li key={item.id} className="active-local">
              <p>Invitación {item.id} · {states[item.estado]}</p>
              <p>Vence el <time dateTime={item.vence_en}>{dateFormat.format(new Date(item.vence_en))}</time></p>
              {item.estado === 'pendiente' && (
                <button
                  className="button-secondary" type="button" disabled={pending}
                  onClick={() => revoke(item.id)} aria-label={`Revocar invitación ${item.id}`}
                >Revocar</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
