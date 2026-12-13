import { useCallback, useLayoutEffect, useRef, useState } from 'react'

const mobileMenuQuery = '(max-width: 1000px)'

const sectionTitles = {
  dashboard: 'Inicio',
  catalog: 'Catálogo',
  stock: 'Inventario',
  events: 'Eventos y cálculos',
  purchasing: 'Compras',
  invitations: 'Invitaciones',
}

export default function AppShell({
  children, entries, section, onSectionChange, local, locals, user, pending, createLocalRef, creating, createLocalDisabled,
  onLocalChange, onLogout, onCreateLocal,
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuButton = useRef(null)
  const sidebar = useRef(null)
  const heading = useRef(null)
  const focusAfterClose = useRef(null)
  const title = entries.find((entry) => entry.id === section)?.label ?? sectionTitles[section] ?? 'BarFlow'

  const closeMenu = useCallback((focusTarget = menuButton.current) => {
    focusAfterClose.current = focusTarget
    setMenuOpen(false)
  }, [])

  useLayoutEffect(() => {
    if (!menuOpen) {
      focusAfterClose.current?.focus()
      focusAfterClose.current = null
      return undefined
    }

    const panel = sidebar.current
    const mobile = window.matchMedia(mobileMenuQuery)
    const closeButton = panel.querySelector('button')
    closeButton.focus()
    const focusFrame = requestAnimationFrame(() => {
      if (!panel.contains(document.activeElement)) closeButton.focus()
    })

    function onKeyDown(event) {
      if (event.key === 'Escape') {
        event.preventDefault()
        closeMenu()
      }
      if (event.key !== 'Tab') return

      const buttons = [...panel.querySelectorAll('button:not(:disabled)')]
      const current = buttons.indexOf(document.activeElement)
      const offset = event.shiftKey ? -1 : 1
      const next = current === -1 ? (event.shiftKey ? buttons.length - 1 : 0) :
        (current + offset + buttons.length) % buttons.length
      event.preventDefault()
      buttons[next]?.focus()
    }

    function onViewportChange(event) {
      if (!event.matches) closeMenu(panel.querySelector('[aria-current="page"]:not(:disabled)') ?? heading.current)
    }

    window.addEventListener('keydown', onKeyDown)
    mobile.addEventListener('change', onViewportChange)
    return () => {
      cancelAnimationFrame(focusFrame)
      window.removeEventListener('keydown', onKeyDown)
      mobile.removeEventListener('change', onViewportChange)
    }
  }, [closeMenu, menuOpen])

  function navigate(id) {
    onSectionChange(id)
    if (menuOpen) closeMenu(heading.current)
  }

  return (
    <div className="app-shell">
      {menuOpen && <div className="sidebar-backdrop" aria-hidden="true" onClick={() => closeMenu()} />}
      <aside className={`app-sidebar${menuOpen ? ' is-open' : ''}`} id="app-sidebar" ref={sidebar}
        role={menuOpen ? 'dialog' : undefined} aria-modal={menuOpen || undefined}
        aria-label={menuOpen ? 'Menú principal' : undefined}>
        <div className="sidebar-brand">
          <span className="brand-mark" aria-hidden="true">B</span><span>BarFlow</span>
          {menuOpen && <button className="sidebar-close" type="button" aria-label="Cerrar menú" onClick={() => closeMenu()}>
            <span aria-hidden="true">×</span>
          </button>}
        </div>
        <p className="sidebar-caption">GESTIÓN DEL LOCAL</p>
        <nav className="sidebar-nav" id="primary-navigation" aria-label="Navegación principal">
          {entries.map(({ id, label, icon }) => (
            <button key={id} type="button" className={`nav-item${section === id ? ' is-active' : ''}`}
              disabled={!local} aria-current={section === id ? 'page' : undefined}
              aria-pressed={section === id}
              onClick={() => navigate(id)}>
              <span className="nav-icon" aria-hidden="true">{icon}</span><span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-footer"><span className="status-dot" aria-hidden="true" /> Operación del local</div>
      </aside>

      <div className="app-main" inert={menuOpen}>
        <header className="app-header">
          <button ref={menuButton} className="menu-toggle" type="button" aria-label="Abrir menú"
            aria-expanded={menuOpen} aria-controls="app-sidebar"
            onClick={() => setMenuOpen(window.matchMedia(mobileMenuQuery).matches)}>
            <span aria-hidden="true">☰</span>
          </button>
          <div className="header-context">
            <span className="header-eyebrow">BARFLOW / LOCAL</span>
            <h1 ref={heading} tabIndex={-1}>{title}</h1>
          </div>
          <div className="header-actions">
            <label className="local-picker">
              <span>Local activo</span>
              <select aria-label="Local activo" value={local?.id ?? ''} disabled={pending || !locals?.length}
                onChange={(event) => onLocalChange(event.target.value)}>
                <option value="" disabled>{locals === null ? 'Cargando locales…' : 'Seleccionar local'}</option>
                {locals?.map((item) => <option key={item.id} value={item.id}>{item.nombre}</option>)}
              </select>
            </label>
            <div className="user-chip"><span className="user-avatar" aria-hidden="true">{user.email?.[0]?.toUpperCase() ?? 'U'}</span>
              <span className="user-email">{user.email ?? 'Cuenta'}</span></div>
            <button type="button" className="button-secondary logout-button" disabled={pending} onClick={onLogout}>
              Cerrar sesión
            </button>
          </div>
        </header>
        <main className="workspace-content" id="main-content" aria-labelledby="page-title">
          <h2 className="visually-hidden" id="page-title">{title}</h2>
          {onCreateLocal && <button ref={createLocalRef} type="button" className="create-local-action" disabled={createLocalDisabled}
            aria-expanded={creating} aria-controls={creating ? 'create-local-form' : undefined}
            onClick={onCreateLocal}>Crear local</button>}
          {children}
        </main>
      </div>
    </div>
  )
}
