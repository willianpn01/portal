import { useEffect, useState } from 'react'
import { api } from '../api'
import Icon from './Icon'
import { Sheet, useDialog, useToast } from './ui'

// Navega só por pastas e devolve o caminho relativo escolhido.
export default function FolderPicker({ title = 'Escolher pasta', initial = '', confirmLabel = 'Usar esta pasta', onPick, onClose }) {
  const [path, setPath] = useState(initial)
  const [dirs, setDirs] = useState([])
  const [error, setError] = useState('')
  const dialog = useDialog()
  const toast = useToast()

  const load = (p) =>
    api('/api/files/list', { query: { path: p, dirs_only: true } })
      .then((d) => { setDirs(d.items); setPath(d.path); setError('') })
      .catch((e) => (e.status === 404 && p ? load('') : setError(e.message)))

  useEffect(() => { load(initial) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const newFolder = async () => {
    const name = await dialog.prompt('Nome da nova pasta')
    if (!name) return
    try {
      await api('/api/files/mkdir', { method: 'POST', body: { dir: path, name } })
      load(path ? `${path}/${name}` : name)
    } catch (e) { toast(e.message, 'error') }
  }

  const parts = path ? path.split('/') : []
  return (
    <Sheet title={title} onClose={onClose}>
      <div className="crumbs small">
        <button onClick={() => load('')}>Início</button>
        {parts.map((p, i) => (
          <span key={i}>/<button onClick={() => load(parts.slice(0, i + 1).join('/'))}>{p}</button></span>
        ))}
      </div>
      {error && <p className="error-text">{error}</p>}
      <div className="picker-list">
        {dirs.length === 0 && <p className="muted pad">Nenhuma subpasta.</p>}
        {dirs.map((d) => (
          <button key={d.path} className="picker-item" onClick={() => load(d.path)}><Icon name="folder" /> {d.name}</button>
        ))}
      </div>
      <div className="row gap pad">
        <button className="btn ghost" onClick={newFolder}><Icon name="plus" /> Nova pasta</button>
        <button className="btn primary grow" onClick={() => onPick(path)}>{confirmLabel}</button>
      </div>
      {dialog.element}
    </Sheet>
  )
}
