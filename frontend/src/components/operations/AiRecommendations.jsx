import { useCallback, useEffect, useId, useRef, useState } from 'react'
import useOperationData from './useOperationData.js'

const origins = { lista: 'Gemini', fallback: 'Cálculo tradicional', pendiente: 'Generación en curso' }
const decisions = { aceptar: 'Aceptada', rechazar: 'Rechazada', ajustar: 'Ajustada' }
const fallbackMessages = {
  ia_no_configurada: 'Gemini no está configurado.',
  sdk_no_disponible: 'La integración con Gemini todavía no está disponible.',
  modelo_no_disponible: 'El modelo configurado no está disponible.',
  acceso_proveedor: 'Gemini no autorizó la solicitud.',
  cuota_proveedor: 'Gemini alcanzó su límite de solicitudes.',
  timeout: 'Gemini tardó demasiado en responder.',
  error_red: 'No se pudo conectar con Gemini.',
  respuesta_invalida: 'La respuesta de Gemini no cumplió las reglas de BarFlow.',
  contexto_fuera_de_limites: 'La versión supera el alcance de la recomendación.',
  intento_vencido: 'El intento de generación venció.',
}

function beverageLabel(row) {
  const name = [row.bebida_nombre, row.bebida_marca].filter(Boolean).join(' ')
  return name + ' · ' + row.envase + ' ' + row.volumen_envase_ml + ' ml'
}

function AiFeedbackForm({ suggestion, disabled, onSubmit }) {
  const [adjusting, setAdjusting] = useState(false)
  const names = new Map(suggestion.base.map((row) => [row.bebida_id, beverageLabel(row)]))
  const latest = suggestion.feedback.at(-1)
  const adjustments = new Map(latest?.ajustes.map((line) => [line.bebida_id, line.cantidad_envases]))

  function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const ajustes = suggestion.recomendaciones.map((row) => ({
      bebida_id: row.bebida_id, cantidad_envases: Number(fields.get(row.bebida_id)),
    })).filter((row, index) => row.cantidad_envases !== suggestion.recomendaciones[index].cantidad_envases)
    if (ajustes.length) onSubmit({ accion: 'ajustar', ajustes })
  }

  return (
    <>
      <h4>Feedback</h4>
      <div className="operation-actions">
        <button type="button" disabled={disabled} onClick={() => onSubmit({ accion: 'aceptar' })}>Aceptar recomendación</button>
        <button type="button" disabled={disabled} className="button-secondary"
          onClick={() => onSubmit({ accion: 'rechazar' })}>Rechazar recomendación</button>
        <button type="button" disabled={disabled} className="button-secondary" aria-expanded={adjusting}
          onClick={() => setAdjusting(!adjusting)}>Ajustar recomendación</button>
      </div>
      {adjusting && (
        <form className="workspace-form" onSubmit={submit}>
          <fieldset disabled={disabled}>
            {suggestion.recomendaciones.map((row) => (
              <label className="operation-field" key={row.bebida_id}>
                Envases para {names.get(row.bebida_id)}
                <input type="number" name={row.bebida_id} required min="0" max="4294967295" step="1"
                  defaultValue={adjustments.get(row.bebida_id) ?? row.cantidad_envases} />
              </label>
            ))}
            <button type="submit">Guardar ajuste como feedback</button>
          </fieldset>
        </form>
      )}
      {suggestion.feedback.length > 0 && (
        <ul aria-label="Historial de feedback">
          {suggestion.feedback.map((row) => (
            <li key={row.id}>{decisions[row.accion]} · {new Date(row.creado_en).toLocaleString('es-AR')}
              {row.ajustes.length > 0 && <ul>{row.ajustes.map((line) => (
                <li key={line.bebida_id}>{names.get(line.bebida_id)} · {line.cantidad_envases} envases</li>
              ))}</ul>}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function SuggestionDetail({ suggestion, disabled, onFeedback }) {
  const recommended = new Map(suggestion.recomendaciones.map((row) => [row.bebida_id, row]))
  return (
    <div className="operation-group">
      <h4>{origins[suggestion.estado]} · versión de cálculo {suggestion.calculo_version}</h4>
      {suggestion.estado === 'fallback' && (
        <p role="status">{fallbackMessages[suggestion.motivo_fallback] ?? 'Gemini no está disponible.'} Se mantiene el cálculo original.</p>
      )}
      {suggestion.estado === 'pendiente' && <p role="status">Generando recomendación…</p>}
      {suggestion.origen === 'gemini' && <p>Modelo {suggestion.modelo}{!suggestion.historial_consumo_disponible && ' · Sin historial de consumo'}</p>}
      <ul aria-label="Comparación de cantidades">
        {suggestion.base.map((row) => {
          const match = recommended.get(row.bebida_id)
          return (
            <li key={row.bebida_id}>
              <strong>{beverageLabel(row)}</strong>
              <p>Tradicional {row.cantidad_base} envases
                {match && ' · Gemini ' + match.cantidad_envases + ' envases · Diferencia ' + match.diferencia}</p>
              {match && <p>{match.justificacion}</p>}
            </li>
          )
        })}
      </ul>
      {suggestion.advertencias.length > 0 && <ul aria-label="Advertencias">{suggestion.advertencias.map((text, index) => (
        <li key={index}>{text}</li>
      ))}</ul>}
      {suggestion.origen === 'gemini' && <AiFeedbackForm suggestion={suggestion} disabled={disabled} onSubmit={onFeedback} />}
    </div>
  )
}

function AiSuggestion({ client, path, onSessionEnd }) {
  const load = useCallback((signal) => client.read(path, signal), [client, path])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)
  const suggestion = data?.sugerencia
  const waiting = suggestion?.estado === 'pendiente'
  useEffect(() => {
    if (!waiting || pending || error) return undefined
    const interval = setInterval(refresh, 1500)
    return () => clearInterval(interval)
  }, [waiting, pending, error, refresh])

  return (
    <>
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Actualizar recomendación</button></p>}
      {!suggestion && !error && <p role="status">Cargando recomendación…</p>}
      {suggestion && <SuggestionDetail key={suggestion.feedback.length} suggestion={suggestion}
        disabled={pending} onFeedback={(payload) => run(() => client.write(path + '/feedback', payload))} />}
    </>
  )
}

export default function AiRecommendations({ client, calculationPath, version, onSessionEnd }) {
  const path = calculationPath + '/ai-suggestions'
  const panelId = useId()
  const [selected, setSelected] = useState(null)
  const [cursor, setCursor] = useState(null)
  const requestKey = useRef(null)
  const load = useCallback((signal) => client.read(path + (cursor ? '?antes=' + cursor : ''), signal),
    [client, path, cursor])
  const { data, pending, error, run, refresh } = useOperationData(load, onSessionEnd)

  function generate() {
    run(async () => {
      requestKey.current ??= crypto.randomUUID()
      try {
        const result = await client.write(path, {}, 'POST', requestKey.current)
        requestKey.current = null
        setSelected(result.sugerencia.id)
      } catch (failure) {
        if (failure.status >= 400 && failure.status < 500) requestKey.current = null
        throw failure
      }
    })
  }

  return (
    <section aria-labelledby={panelId}>
      <h3 id={panelId}>Recomendaciones · versión {version}</h3>
      <div className="operation-actions">
        <button type="button" disabled={pending} onClick={generate}>Generar recomendación</button>
        <button type="button" disabled={pending} className="button-secondary" onClick={refresh}>Actualizar historial</button>
      </div>
      {pending && <p role="status">Procesando solicitud…</p>}
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p role="status">Cargando historial…</p>}
      {data?.sugerencias.length === 0 && <p>Todavía no hay recomendaciones para esta versión.</p>}
      <ul className="local-list" aria-label="Historial de recomendaciones">
        {data?.sugerencias.map((row) => (
          <li key={row.id}>
            <button type="button" className="button-secondary" aria-pressed={selected === row.id}
              disabled={pending} onClick={() => setSelected(row.id)}>
              Recomendación {row.version} · {origins[row.estado]}
            </button>
          </li>
        ))}
      </ul>
      <div className="operation-actions">
        {data?.siguiente && <button type="button" disabled={pending} className="button-secondary"
          onClick={() => setCursor(data.siguiente)}>Ver anteriores</button>}
        {cursor && <button type="button" disabled={pending} className="button-secondary"
          onClick={() => setCursor(null)}>Volver a las más recientes</button>}
      </div>
      {selected && <AiSuggestion key={selected} client={client} path={path + '/' + selected} onSessionEnd={onSessionEnd} />}
    </section>
  )
}
