import { useId } from 'react'

export default function OperationForm({ fields, values = {}, label, pending, onSubmit }) {
  const id = useId()
  function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    for (const { name, type } of fields) {
      if (type === 'integer') data[name] = data[name] === '' ? null : Number(data[name])
      if (type === 'datetime-local') data[name] = new Date(data[name]).toISOString()
    }
    onSubmit(data)
  }

  return (
    <form className="workspace-form" onSubmit={submit}>
      <fieldset disabled={pending}>
        {fields.map(({ name, label: caption, options, optional, type, ...props }) => {
          const inputId = id + '-' + name
          return (
            <div className="operation-field" key={name}>
              <label htmlFor={inputId}>{caption}</label>
              {options ? (
                <select id={inputId} name={name} defaultValue={values[name] ?? ''} required={!optional}>
                  <option value="">Seleccioná una opción</option>
                  {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                </select>
              ) : (
                <input {...props} id={inputId} name={name} defaultValue={values[name] ?? ''}
                  type={type === 'integer' ? 'number' : type} required={!optional} />
              )}
            </div>
          )
        })}
        <button type="submit">{label}</button>
      </fieldset>
    </form>
  )
}
