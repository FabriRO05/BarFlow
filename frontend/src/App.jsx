import { useCallback, useEffect, useLayoutEffect, useState } from 'react'
import { api, errorMessage } from './api.js'
import AuthForm from './components/AuthForm.jsx'
import ContentPanel from './components/ContentPanel.jsx'
import InvitationAcceptance from './components/InvitationAcceptance.jsx'
import LocalWorkspace from './components/LocalWorkspace.jsx'
import { takeInvitationFromLocation } from './invitationLink.js'

export default function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState('')
  const [invitation, setInvitation] = useState(null)
  const [joinedLocal, setJoinedLocal] = useState(null)

  useLayoutEffect(() => {
    function receiveInvitation() {
      const token = takeInvitationFromLocation()
      if (token !== null) setInvitation(token)
    }
    receiveInvitation()
    window.addEventListener('hashchange', receiveInvitation)
    return () => window.removeEventListener('hashchange', receiveInvitation)
  }, [])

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
    setJoinedLocal(null)
  }, [])

  function finishInvitation(local) {
    setInvitation(null)
    setJoinedLocal(local)
  }

  if (!loading && user && invitation === null) {
    return <LocalWorkspace user={user} onSessionEnd={endSession} joinedLocal={joinedLocal} />
  }

  return (
    <ContentPanel>
      <p className="brand">BarFlow</p>
      {loading && <p role="status">Comprobando tu sesión…</p>}
      {!loading && invitation !== null && (
        <InvitationAcceptance
          key={invitation}
          token={invitation} user={user} notice={notice} onLogin={setUser} onSessionEnd={endSession}
          onAccepted={finishInvitation} onCancel={() => setInvitation(null)}
        />
      )}
      {!loading && invitation === null && (
        user
          ? <LocalWorkspace user={user} onSessionEnd={endSession} joinedLocal={joinedLocal} />
          : <AuthForm onLogin={setUser} notice={notice} />
      )}
    </ContentPanel>
  )
}
