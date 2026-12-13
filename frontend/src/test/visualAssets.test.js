import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'

it('declara el SVG local del favicon y el recurso es un SVG válido', () => {
  const parser = new DOMParser()
  const html = parser.parseFromString(readFileSync('index.html', 'utf8'), 'text/html')
  const favicon = html.querySelector('link[rel="icon"]')
  expect(favicon?.getAttribute('type')).toBe('image/svg+xml')
  expect(favicon?.getAttribute('href')).toBe('/favicon.svg')

  const svg = parser.parseFromString(readFileSync(`public${favicon.getAttribute('href')}`, 'utf8'), 'image/svg+xml')
  expect(svg.querySelector('parsererror')).toBeNull()
  expect(svg.documentElement.namespaceURI).toBe('http://www.w3.org/2000/svg')
  expect(svg.documentElement.localName).toBe('svg')
  expect(svg.documentElement.hasAttribute('viewBox')).toBe(true)
  expect(svg.querySelector('path[d]')).not.toBeNull()
  expect(svg.querySelector('[href], [src], image, use')).toBeNull()
})

it('declara una sola columna para la cuadrícula de indicadores móvil', () => {
  const sheet = document.createElement('style')
  sheet.textContent = readFileSync('src/styles.css', 'utf8')
  document.head.append(sheet)

  try {
    const mobile = [...sheet.sheet.cssRules].find((rule) => rule.conditionText === '(max-width: 680px)')
    const grid = [...mobile.cssRules].find((rule) => rule.selectorText === '.metric-grid')
    expect(grid.style.getPropertyValue('grid-template-columns')).toMatch(/^minmax\(0(?:px)?, 1fr\)$/)
  } finally {
    sheet.remove()
  }
})
