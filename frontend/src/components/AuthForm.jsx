import { useState } from 'react'
import { api, errorMessage } from '../api.js'

export default function AuthForm({ onLogin, notice, headingLevel = 1 }) {
  const [registering, setRegistering] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState(notice)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const Heading = headingLevel === 2 ? 'h2' : 'h1'

  function switchForm() {
    setRegistering(!registering)
    setPassword('')
    setMessage('')
    setError('')
  }

  async function submit(event) {
    event.preventDefault()
    setPending(true)
    setError('')
    setMessage('')
    try {
      if (registering) {
        const result = await api.register({ email, password })
        setRegistering(false)
        setPassword('')
        setMessage(result.message)
      } else {
        const { user } = await api.login({ email, password })
        onLogin(user)
      }
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <Heading>{registering ? 'Creá tu cuenta' : 'Iniciá sesión'}</Heading>
      {message && <p role="status">{message}</p>}
      <form className="workspace-form" onSubmit={submit}>
        <fieldset disabled={pending}>
          <label htmlFor="auth-email">Correo electrónico</label>
          <input
            id="auth-email" name="email" type="text" inputMode="email" autoComplete="username"
            required value={email} onChange={(event) => setEmail(event.target.value)}
          />
          <label htmlFor="auth-password">Contraseña</label>
          <input
            id="auth-password" name="password" type="password" required
            autoComplete={registering ? 'new-password' : 'current-password'}
            aria-describedby={registering ? 'password-policy' : undefined}
            value={password} onChange={(event) => setPassword(event.target.value)}
          />
          {registering && <small id="password-policy">Usá entre 15 y 128 caracteres.</small>}
          <button type="submit">{registering ? 'Registrarme' : 'Ingresar'}</button>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      <button className="button-secondary" type="button" onClick={switchForm} disabled={pending}>
        {registering ? 'Ya tengo cuenta' : 'Crear una cuenta'}
      </button>
    </>
  )
}
