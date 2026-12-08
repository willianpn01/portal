import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtSize } from '../api'
import Icon from '../components/Icon'
import { useDialog, useToast } from '../components/ui'

export default function TrashPage() {
  const [items, setItems] = useState(null)
  const dialog = useDialog()
  const toast = useToast()
  const load = () => api('/api/files/trash').then(setItems).catch((e) => toast(e.message, 'error'))
  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const restore = async (it) => {
    const call = (overwrite) => api('/api/files/trash/restore', { method: 'POST', body: { ids: [it.id], overwrite } })
    try {
      await call(false)
      toast('Restaurado')
    } catch (e) {
      if (!e.isConflict) return toast(e.message, 'error')
      if (await dialog.confirm(`Já existe “${it.original_path}”. Substituir? O atual vai para a lixeira.`, { okLabel: 'Substituir', danger: true })) {
        await call(true).then(() => toast('Restaurado'), (err) => toast(err.message, 'error'))
      }
    }
    load()
  }

  const purge = async (ids, all = false) => {
    const msg = all ? 'Apagar DE VEZ tudo o que está na lixeira? Não dá para desfazer.' : 'Apagar de vez? Não dá para desfazer.'
    if (!(await dialog.confirm(msg, { okLabel: 'Apagar de vez', danger: true }))) return
    await api('/api/files/trash/purge', { method: 'POST', query: all ? { all: true } : {}, body: { ids } }).catch((e) => toast(e.message, 'error'))
    load()
  }

  return (
    <div className="page">
      <header className="topbar">
        <Link className="icon-btn" to="/arquivos" aria-label="Voltar"><Icon name="back" /></Link>
        <h1 className="grow">Lixeira</h1>
        {items?.length > 0 && <button className="btn danger small" onClick={() => purge([], true)}>Esvaziar</button>}
      </header>
      <ul className="list">
        {items?.length === 0 && <li className="muted pad">A lixeira está vazia.</li>}
        {items?.map((it) => (
          <li key={it.id} className="item">
            <span className="item-icon"><Icon name={it.is_dir ? 'folder' : 'file'} /></span>
            <span className="item-main">
              <span className="item-name">{it.original_path}</span>
              <span className="item-meta">{fmtSize(it.size)} · apagado em {new Date(it.deleted_at + 'Z').toLocaleString('pt-BR')}</span>
            </span>
            <button className="btn small" onClick={() => restore(it)}>Restaurar</button>
            <button className="icon-btn" aria-label="Apagar de vez" onClick={() => purge([it.id])}><Icon name="x" /></button>
          </li>
        ))}
      </ul>
      {dialog.element}
    </div>
  )
}
