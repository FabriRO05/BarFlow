import { useRef } from 'react'

export default function usePurchaseWrite(client) {
  const attempts = useRef(new Map())

  return async (path, payload) => {
    const request = JSON.stringify([path, payload])
    let key = attempts.current.get(request)
    if (!key) {
      key = crypto.randomUUID()
      attempts.current.set(request, key)
    }
    const response = await client.write(path, payload, 'POST', key)
    attempts.current.delete(request)
    return response
  }
}
