import { render, screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import ContentPanel from './ContentPanel.jsx'

it('renderiza el contenido hijo dentro del contenedor principal', () => {
  render(
    <ContentPanel>
      <h2>Contenido de ejemplo</h2>
    </ContentPanel>,
  )

  const panel = screen.getByRole('main')

  expect(panel).toHaveClass('content-panel')
  expect(within(panel).getByRole('heading', { name: 'Contenido de ejemplo' })).toBeVisible()
})
