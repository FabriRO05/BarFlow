export function takeInvitationFromLocation() {
  const url = new URL(window.location.href)
  const { hash } = url
  const prefix = '#invitacion='
  if (!hash.startsWith(prefix)) return null
  url.hash = ''
  window.history.replaceState(window.history.state, '', url)
  const token = hash.slice(prefix.length)
  return /^[A-Za-z0-9_-]{43}$/.test(token) ? token : ''
}
