import { useEffect, useRef, useState } from 'react'
import { api, errorMessage } from '../api.js'
import AuthForm from './AuthForm.jsx'

export default function InvitationAcceptance({
  token, user, notice, onLogin, onSessionEnd, onAccepted, onCancel,
}) {
  const [invitation, setInvitation] = useState(null)
  const [previewError, setPreviewError] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [unavailable, setUnavailable] = useState(false)
  const [previewAttempt, setPreviewAttempt] = useState(0)
  const acceptance = useRef(null)

  useEffect(() => () => acceptance.current?.abort(), [])

  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    api.previewInvitation(token, controller.signal).then(({ invitation: result }) => {
      if (!controller.signal.aborted) setInvitation(result)
    }).catch((failure) => {
      if (!controller.signal.aborted) {
        setPreviewError(errorMessage(failure))
        setUnavailable(failure.status === 404)
      }
    })
    return () => controller.abort()
  }, [token, previewAttempt])

  async function accept() {
    const controller = new AbortController()
    acceptance.current = controller
    setPending(true)
    setError('')
    try {
      const { local } = await api.acceptInvitation(token, controller.signal)
      if (!controller.signal.aborted) onAccepted(local)
    } catch (failure) {
      if (controller.signal.aborted) return
      if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
      else {
        setError(errorMessage(failure))
        setUnavailable(failure.status === 404 || failure.status === 409)
      }
    } finally {
      if (!controller.signal.aborted) setPending(false)
    }
  }

  return (
    <>
      <h1>Invitación a un local</h1>
      {!token && <p role="alert">Invitación no disponible.</p>}
      {token && !invitation && !previewError && <p role="status">Comprobando la invitación…</p>}
      {previewError && <p role="alert">{previewError}</p>}
      {previewError && !unavailable && (
        <button type="button" onClick={() => {
          setPreviewError('')
          setPreviewAttempt((attempt) => attempt + 1)
        }}>Volver a intentar</button>
      )}
      {invitation && (
        <>
          <p>Te invitaron a <strong>{invitation.local.nombre}</strong> como encargado.</p>
          {user ? (
            <>
              <p>Vas a ingresar con {user.email}.</p>
              {!unavailable && (
                <button type="button" onClick={accept} disabled={pending}>Aceptar invitación</button>
              )}
            </>
          ) : <AuthForm onLogin={onLogin} notice={notice} headingLevel={2} />}
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <p>
        <button className="button-secondary" type="button" disabled={pending} onClick={onCancel}>
          Salir de la invitación
        </button>
      </p>
    </>
  )
}
