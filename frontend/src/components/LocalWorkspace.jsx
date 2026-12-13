import { useEffect, useRef, useState } from 'react'
import { api, errorMessage } from '../api.js'
import AppShell from './AppShell.jsx'
import LocalModules from './operations/LocalModules.jsx'

const types = { establecimiento: 'Establecimiento', privado: 'Privado' }

function localStorageKey(userId) {
  return `barflow.activeLocal.${userId}`
}

function readRememberedLocal(userId) {
  try {
    return window.localStorage.getItem(localStorageKey(userId))
  } catch {
    return null
  }
}

function rememberLocal(userId, localId) {
  try {
    if (localId) window.localStorage.setItem(localStorageKey(userId), localId)
    else window.localStorage.removeItem(localStorageKey(userId))
  } catch {
    // La selección sigue funcionando aunque el navegador no permita persistirla.
  }
}
export default function LocalWorkspace({ user, onSessionEnd, joinedLocal = null }) {
  const [locals, setLocals] = useState(null)
  const [active, setActive] = useState(joinedLocal)
  const [section, setSection] = useState('dashboard')
  const [nombre, setNombre] = useState('')
  const [tipo, setTipo] = useState('establecimiento')
  const [creating, setCreating] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const localName = useRef(null)
  const createAction = useRef(null)

  useEffect(() => {
    if (joinedLocal) {
      setActive(joinedLocal)
      setSection('dashboard')
      rememberLocal(user.id, joinedLocal.id)
    }
  }, [joinedLocal, user.id])

  useEffect(() => {
    if (creating) localName.current?.focus()
  }, [creating])

  useEffect(() => {
    const controller = new AbortController()
    async function loadLocals() {
      try {
        const result = await api.locals(controller.signal)
        if (!controller.signal.aborted) {
          setLocals(result.locals)
          const remembered = result.locals.find((local) => local.id === readRememberedLocal(user.id))
          const selected = joinedLocal ?? remembered
          if (selected) {
            setActive(selected)
            setSection('dashboard')
            rememberLocal(user.id, selected.id)
          } else if (readRememberedLocal(user.id)) {
            rememberLocal(user.id, null)
          }
        }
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
  }, [joinedLocal, onSessionEnd, user.id])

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
      setSection('dashboard')
      rememberLocal(user.id, local.id)
      closeCreate()
    })
  }

  function closeCreate() {
    setCreating(false)
    setNombre('')
    setTipo('establecimiento')
  }

  const entries = [
    { id: 'dashboard', label: 'Dashboard', icon: '⌂' },
    { id: 'catalog', label: 'Catálogo', icon: '◈' },
    { id: 'stock', label: 'Inventario', icon: '▦' },
    { id: 'events', label: 'Eventos y cálculos', icon: '◷' },
    { id: 'purchasing', label: active?.rol === 'dueno' ? 'Compras' : 'Recepciones', icon: '▤' },
    ...(active?.rol === 'dueno' ? [{ id: 'invitations', label: 'Invitaciones', icon: '✉' }] : []),
  ]

  return (
    <AppShell
      entries={entries}
      section={section}
      onSectionChange={setSection}
      local={active}
      locals={locals}
      user={user}
      pending={pending}
      creating={creating}
      createLocalDisabled={pending || locals === null}
      createLocalRef={createAction}
      onLocalChange={(id) => run(async () => {
        const { local } = await api.local(id)
        setActive(local)
        setSection('dashboard')
        rememberLocal(user.id, local.id)
      })}
      onCreateLocal={() => {
        if (creating) localName.current?.focus()
        else setCreating(true)
      }}
      onLogout={() => run(async () => {
        await api.logout()
        onSessionEnd('Cerraste sesión.')
      })}
    >
      <div className="workspace-stack">
        {error && <p role="alert" className="inline-error">{error}</p>}
        {locals === null && <p role="status" className="loading-summary">Cargando locales…</p>}
        {locals?.length === 0 && !error && !creating && <section className="empty-workspace">
          <p className="section-kicker">PRIMEROS PASOS</p>
          <h2>Todavía no tenés locales</h2>
          <p>Creá tu primer local para empezar a organizar el catálogo, el inventario y los eventos.</p>
        </section>}
        {locals?.length > 0 && !active && <section className="empty-workspace">
          <p className="section-kicker">ESPACIOS DISPONIBLES</p>
          <h2>Elegí un local para continuar</h2>
          <p>Seleccioná el espacio de trabajo desde el encabezado.</p>
        </section>}
        {creating && (
          <form className="workspace-form create-local-form" id="create-local-form" aria-labelledby="create-local-title" onSubmit={submit}>
            <h2 id="create-local-title">Nuevo local</h2>
            <fieldset disabled={pending}>
              <label htmlFor="local-name">Nombre del local</label>
              <input id="local-name" name="nombre" required ref={localName} value={nombre}
                onChange={(event) => setNombre(event.target.value)} />
              <label htmlFor="local-type">Tipo de local</label>
              <select id="local-type" name="tipo" value={tipo} onChange={(event) => setTipo(event.target.value)}>
                {Object.entries(types).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              <div className="operation-actions">
                <button type="submit">Guardar local</button>
                <button type="button" className="button-secondary" onClick={() => {
                  closeCreate()
                  setError('')
                  requestAnimationFrame(() => createAction.current?.focus())
                }}>Cancelar</button>
              </div>
            </fieldset>
          </form>
        )}
        {active && <LocalModules key={active.id} local={active} onSessionEnd={onSessionEnd}
          section={section} onSectionChange={setSection} />}
      </div>
    </AppShell>
  )
}
