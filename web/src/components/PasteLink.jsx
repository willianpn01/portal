import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { loadPrefs } from '../pages/Downloads'
import Icon from './Icon'
import { useToast } from './ui'

// "Colar link" do Início: manda direto para a fila com as opções salvas na aba Downloads.
// (O portal é HTTP: o celular não deixa ler a área de transferência sozinho, então o usuário cola.)
export default function PasteLink({ onClose, onQueued }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)
  const toast = useToast()
  const prefs = loadPrefs()

  useEffect(() => { input.current?.focus() }, [])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const r = await api('/api/downloads', {
        method: 'POST',
        body: { urls: text, kind: prefs.kind, max_height: prefs.kind === 'video' && prefs.res ? Number(prefs.res) : null,
          playlist: false, subtitles: false, subfolder: prefs.subfolder },
      })
      toast(r.ids.length === 1 ? 'Link na fila' : `${r.ids.length} links na fila`)
      onQueued?.()
      onClose()
    } catch (err) {
      setError(err.message)
    }
    setBusy(false)
  }

  return (
    <div className="backdrop center" onClick={onClose}>
      <form className="dialog" onClick={(e) => e.stopPropagation()} onSubmit={submit} aria-labelledby="paste-title">
        <h2 id="paste-title">Novo download</h2>
        <p className="muted small">
          {prefs.kind === 'audio' ? 'Áudio (mp3)' : `Vídeo até ${prefs.res ? `${prefs.res}p` : 'a melhor resolução'}`} em <b>{prefs.subfolder || 'Portal'}</b>.
          Para mudar, use a aba Downloads.
        </p>
        <textarea ref={input} rows={3} inputMode="url" placeholder="Cole o link aqui (um ou vários)" value={text} onChange={(e) => setText(e.target.value)} required />
        {error && <p className="error-text small" role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={onClose}>Cancelar</button>
          <button className="btn primary" disabled={busy}><Icon name="plus" /> {busy ? 'Enviando…' : 'Adicionar à fila'}</button>
        </div>
      </form>
    </div>
  )
}
