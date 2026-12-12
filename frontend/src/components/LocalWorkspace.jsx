import { useEffect, useState } from 'react'
import { api, errorMessage } from '../api.js'
import LocalInvitations from './LocalInvitations.jsx'

const types = { establecimiento: 'Establecimiento', privado: 'Privado' }
const roles = { dueno: 'Dueño', encargado: 'Encargado' }

export default function LocalWorkspace({ user, onSessionEnd, joinedLocal = null }) {
  const [locals, setLocals] = useState(null)
  const [active, setActive] = useState(joinedLocal)
  const [nombre, setNombre] = useState('')
  const [tipo, setTipo] = useState('establecimiento')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    async function loadLocals() {
      try {
        const result = await api.locals(controller.signal)
        if (!controller.signal.aborted) setLocals(result.locals)
      } catch (failure) {
        if (controller.signal.aborted) return
        if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
        else {
          setLocals([])
          setError(errorMessage(failure))
        }
      }
    }
    loadLocals()
    return () => controller.abort()
  }, [onSessionEnd])

  async function run(action) {
    setPending(true)
    setError('')
    try {
      await action()
    } catch (failure) {
      if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
      else setError(errorMessage(failure))
    } finally {
      setPending(false)
    }
  }

  function submit(event) {
    event.preventDefault()
    run(async () => {
      const { local } = await api.createLocal({ nombre, tipo })
      setLocals((items) => [...items, local])
      setActive(local)
      setNombre('')
    })
  }

  return (
    <>
      <div className="workspace-header">
        <div>
          <h1>Tus locales</h1>
          <p className="workspace-email">{user.email}</p>
        </div>
        <button
          className="button-secondary" type="button" disabled={pending}
          onClick={() => run(async () => {
            await api.logout()
            onSessionEnd('Cerraste sesión.')
          })}
        >
          Cerrar sesión
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {locals === null && <p role="status">Cargando locales…</p>}
      {locals?.length === 0 && !error && <p>Todavía no tenés locales.</p>}
      {locals?.length > 0 && (
        <ul className="local-list" aria-label="Locales disponibles">
          {locals.map((local) => (
            <li key={local.id}>
              <button
                className="button-secondary local-option" type="button" disabled={pending}
                aria-pressed={active?.id === local.id}
                onClick={() => run(async () => {
                  const { local: selected } = await api.local(local.id)
                  setActive(selected)
                })}
              >
                <span>{local.nombre}</span><small>{roles[local.rol]}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
      {active && (
        <section className="active-local" aria-labelledby="active-local-title" aria-live="polite">
          <h2 id="active-local-title">{active.nombre}</h2>
          <p>Local activo · {types[active.tipo]} · {roles[active.rol]}</p>
        </section>
      )}
      {active?.rol === 'dueno' && (
        <LocalInvitations key={active.id} localId={active.id} onSessionEnd={onSessionEnd} />
      )}
      <h2>Creá un local</h2>
      <form className="workspace-form" onSubmit={submit}>
        <fieldset disabled={pending || locals === null}>
          <label htmlFor="local-name">Nombre del local</label>
          <input
            id="local-name" name="nombre" required value={nombre}
            onChange={(event) => setNombre(event.target.value)}
          />
          <label htmlFor="local-type">Tipo de local</label>
          <select id="local-type" name="tipo" value={tipo} onChange={(event) => setTipo(event.target.value)}>
            {Object.entries(types).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <button type="submit">Crear local</button>
        </fieldset>
      </form>
    </>
  )
}
