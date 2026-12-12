import { useCallback, useEffect, useState } from 'react'
import { api, errorMessage } from './api.js'
import AuthForm from './components/AuthForm.jsx'
import ContentPanel from './components/ContentPanel.jsx'
import LocalWorkspace from './components/LocalWorkspace.jsx'

export default function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    async function restoreSession() {
      try {
        const result = await api.session(controller.signal)
        if (!controller.signal.aborted) setUser(result.user)
      } catch (error) {
        if (!controller.signal.aborted && error.status !== 401) setNotice(errorMessage(error))
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }
    restoreSession()
    return () => controller.abort()
  }, [])

  const endSession = useCallback((message) => {
    setUser(null)
    setNotice(message)
  }, [])

  return (
    <ContentPanel>
      <p className="brand">BarFlow</p>
      {loading && <p role="status">Comprobando tu sesión…</p>}
      {!loading && (
        user
          ? <LocalWorkspace user={user} onSessionEnd={endSession} />
          : <AuthForm onLogin={setUser} notice={notice} />
      )}
    </ContentPanel>
  )
}
