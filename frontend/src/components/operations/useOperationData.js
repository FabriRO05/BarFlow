import { useEffect, useState } from 'react'
import { errorMessage } from '../../api.js'

export default function useOperationData(load, onSessionEnd) {
  const [data, setData] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then((value) => {
      if (!controller.signal.aborted) setData(value)
    }).catch((failure) => {
      if (controller.signal.aborted) return
      if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
      else setError(errorMessage(failure))
    })
    return () => controller.abort()
  }, [load, attempt, onSessionEnd])

  async function run(action) {
    setPending(true)
    setError('')
    try {
      await action()
      setData(await load())
    } catch (failure) {
      if (failure.status === 401) onSessionEnd('Tu sesión terminó. Volvé a ingresar.')
      else setError(errorMessage(failure))
    } finally {
      setPending(false)
    }
  }

  function refresh() {
    setError('')
    setAttempt((value) => value + 1)
  }

  return { data, pending, error, run, refresh }
}
