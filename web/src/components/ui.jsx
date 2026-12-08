import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import Icon from './Icon'

// ── Toast ────────────────────────────────────────────────────────────────────
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((text, kind = 'ok') => {
    const id = Math.random()
    setToasts((t) => [...t, { id, text, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'error' ? 7000 : 3000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts">
        {toasts.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}
      </div>
    </ToastCtx.Provider>
  )
}

// ── Folha inferior (menu de ações) ───────────────────────────────────────────
export function Sheet({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="backdrop" onClick={onClose}>
      <div className="sheet" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={title}>
        <div className="sheet-handle" />
        {title && <div className="sheet-title">{title}</div>}
        {children}
      </div>
    </div>
  )
}

export function SheetButton({ icon, children, danger, ...rest }) {
  return (
    <button className={`sheet-btn ${danger ? 'danger' : ''}`} {...rest}>
      <Icon name={icon} />{children}
    </button>
  )
}

// ── Diálogos (confirmar / pedir texto) baseados em promessa ──────────────────
const DialogCtx = createContext(null)

export function useDialog() {
  const [state, setState] = useState(null)
  const resolver = useRef(null)
  const open = (opts) => new Promise((resolve) => { resolver.current = resolve; setState(opts) })
  const close = (value) => { setState(null); resolver.current?.(value) }
  const confirm = (message, { okLabel = 'Confirmar', danger = false } = {}) => open({ type: 'confirm', message, okLabel, danger })
  const prompt = (message, initial = '', { okLabel = 'OK' } = {}) => open({ type: 'prompt', message, initial, okLabel })
  const element = state ? <Dialog {...state} onClose={close} /> : null
  return { confirm, prompt, element }
}

function Dialog({ type, message, initial, okLabel, danger, onClose }) {
  const [value, setValue] = useState(initial || '')
  const inputRef = useRef(null)
  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.focus()
    // Seleciona o nome sem a extensão, como nos gerenciadores de arquivo.
    const dot = (initial || '').lastIndexOf('.')
    el.setSelectionRange(0, dot > 0 ? dot : (initial || '').length)
  }, [initial])
  const submit = (e) => { e.preventDefault(); onClose(type === 'prompt' ? value.trim() || null : true) }
  return (
    <div className="backdrop center" onClick={() => onClose(type === 'prompt' ? null : false)}>
      <form className="dialog" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <p className="dialog-msg">{message}</p>
        {type === 'prompt' && <input ref={inputRef} value={value} onChange={(e) => setValue(e.target.value)} />}
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={() => onClose(type === 'prompt' ? null : false)}>Cancelar</button>
          <button type="submit" className={`btn ${danger ? 'danger' : 'primary'}`}>{okLabel}</button>
        </div>
      </form>
    </div>
  )
}

export { DialogCtx }

export function ProgressBar({ value }) {
  return (
    <div className="progress" aria-valuenow={value ?? 0} role="progressbar">
      <div style={{ width: `${Math.max(0, Math.min(100, value ?? 0))}%` }} />
    </div>
  )
}
