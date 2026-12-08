import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, basename, fmtDate, fmtSize, rawUrl, uploadFile } from '../api'
import FolderPicker from '../components/FolderPicker'
import Icon from '../components/Icon'
import ImageTool, { canConvert } from '../components/ImageTool'
import Player from '../components/Player'
import { ProgressBar, Sheet, SheetButton, useDialog, useToast } from '../components/ui'

const ICONS = { dir: 'folder', video: 'film', audio: 'music', image: 'image', archive: 'archive', text: 'text', other: 'file' }

export default function FilesPage() {
  const [params, setParams] = useSearchParams()
  const path = params.get('p') || ''
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null) // null = fora do modo seleção; Set = em seleção
  const [menuFor, setMenuFor] = useState(null)
  const [picker, setPicker] = useState(null) // { mode: 'move'|'copy', paths }
  const [viewer, setViewer] = useState(null)
  const [editing, setEditing] = useState(null)
  const [addOpen, setAddOpen] = useState(false)
  const [uploads, setUploads] = useState([])
  const fileInput = useRef(null)
  const dialog = useDialog()
  const toast = useToast()

  const load = useCallback(() => {
    api('/api/files/list', { query: { path } })
      .then((d) => { setData(d); setError('') })
      .catch((e) => setError(e.message))
  }, [path])

  useEffect(() => { load(); setSelected(null) }, [load])

  // ?open=<caminho> abre o arquivo direto (usado pelo histórico de downloads).
  useEffect(() => {
    const open = params.get('open')
    if (!open || !data) return
    const it = data.items.find((i) => i.path === open)
    if (it) openItem(it)
    params.delete('open')
    setParams(params, { replace: true })
  }, [data]) // eslint-disable-line react-hooks/exhaustive-deps

  const go = (p) => setParams(p ? { p } : {})

  const openItem = (it) => {
    if (it.link_outside) return toast('Link aponta para fora da pasta do Portal.', 'error')
    if (it.is_dir) return go(it.path)
    if (it.kind === 'video' || it.kind === 'audio' || it.kind === 'image') return setViewer(it)
    window.open(rawUrl(it.path), '_blank')
  }

  // Executa uma operação; em conflito pergunta e repete com overwrite.
  const withConflict = async (fn, verb = 'Substituir') => {
    try {
      return await fn(false)
    } catch (e) {
      if (!e.isConflict) throw e
      const names = e.detail.names.join(', ')
      const ok = await dialog.confirm(`Já existe: ${names}. ${verb}? O item atual vai para a lixeira.`, { okLabel: verb, danger: true })
      if (!ok) return null
      return await fn(true)
    }
  }

  const run = async (fn, okMsg) => {
    try {
      const r = await fn()
      if (r !== null && okMsg) toast(okMsg)
    } catch (e) {
      toast(e.message, 'error')
    }
    load()
  }

  // ── ações ────────────────────────────────────────────────────────────
  const rename = async (it) => {
    setMenuFor(null)
    const name = await dialog.prompt('Novo nome', it.name, { okLabel: 'Renomear' })
    if (!name || name === it.name) return
    run(() => withConflict((overwrite) => api('/api/files/rename', { method: 'POST', body: { path: it.path, new_name: name, overwrite } })), 'Renomeado')
  }

  const trash = async (paths) => {
    setMenuFor(null)
    const label = paths.length === 1 ? `“${basename(paths[0])}”` : `${paths.length} itens`
    if (!(await dialog.confirm(`Mover ${label} para a lixeira?`, { okLabel: 'Mover para a lixeira', danger: true }))) return
    run(() => api('/api/files/trash', { method: 'POST', body: { paths } }), 'Na lixeira')
    setSelected(null)
  }

  const moveTo = (mode, paths) => { setMenuFor(null); setPicker({ mode, paths }) }

  const doMove = (dest) => {
    const { mode, paths } = picker
    setPicker(null)
    setSelected(null)
    run(
      () => withConflict((overwrite) => api('/api/files/move', { method: 'POST', body: { paths, dest, overwrite, as_copy: mode === 'copy' } })),
      mode === 'copy' ? 'Copiado' : 'Movido',
    )
  }

  const zip = async (paths) => {
    setMenuFor(null)
    const suggestion = paths.length === 1 ? basename(paths[0]).replace(/\.[^.]+$/, '') : 'arquivos'
    const name = await dialog.prompt('Nome do arquivo .zip', `${suggestion}.zip`, { okLabel: 'Compactar' })
    if (!name) return
    toast('Compactando…')
    setSelected(null)
    run(() => withConflict((overwrite) => api('/api/files/zip', { method: 'POST', body: { paths, dest: path, name, overwrite } })), 'Zip criado')
  }

  const unzip = (it) => {
    setMenuFor(null)
    toast('Extraindo…')
    run(() => withConflict((overwrite) => api('/api/files/unzip', { method: 'POST', body: { path: it.path, overwrite } })), 'Extraído')
  }

  const newFolder = async () => {
    setAddOpen(false)
    const name = await dialog.prompt('Nome da nova pasta', '', { okLabel: 'Criar' })
    if (!name) return
    run(() => api('/api/files/mkdir', { method: 'POST', body: { dir: path, name } }))
  }

  const onFiles = async (fileList) => {
    setAddOpen(false)
    const files = [...fileList]
    if (fileInput.current) fileInput.current.value = ''
    for (const file of files) {
      const id = Math.random()
      setUploads((u) => [...u, { id, name: file.name, progress: 0 }])
      const progress = (p) => setUploads((u) => u.map((x) => (x.id === id ? { ...x, progress: p * 100 } : x)))
      try {
        await withConflict((overwrite) => uploadFile(path, file, { overwrite, onProgress: progress }))
      } catch (e) {
        toast(`${file.name}: ${e.message}`, 'error')
      }
      setUploads((u) => u.filter((x) => x.id !== id))
      load()
    }
  }

  const toggle = (it) => {
    const s = new Set(selected)
    s.has(it.path) ? s.delete(it.path) : s.add(it.path)
    setSelected(s)
  }

  const parts = path ? path.split('/') : []
  const sel = selected ? [...selected] : []

  return (
    <div className="page">
      <header className="topbar">
        <div className="crumbs">
          <button onClick={() => go('')}><Icon name="home" /> Portal</button>
          {parts.map((p, i) => (
            <span key={i}>/<button onClick={() => go(parts.slice(0, i + 1).join('/'))}>{p}</button></span>
          ))}
        </div>
        <div className="row">
          <button className="icon-btn" onClick={() => setSelected(selected ? null : new Set())} aria-label="Selecionar">
            <Icon name={selected ? 'x' : 'select'} />
          </button>
          <Link className="icon-btn" to="/arquivos/lixeira" aria-label="Lixeira"><Icon name="trash" /></Link>
        </div>
      </header>

      {error && <p className="error-text pad">{error} <button className="link" onClick={() => go('')}>Voltar ao início</button></p>}

      {uploads.map((u) => (
        <div key={u.id} className="upload-row">
          <span className="ellipsis">Enviando {u.name}</span>
          <ProgressBar value={u.progress} />
        </div>
      ))}

      <ul className="list">
        {path && (
          <li className="item" onClick={() => go(parts.slice(0, -1).join('/'))}>
            <span className="item-icon"><Icon name="back" /></span><span className="item-main"><span className="item-name">..</span></span>
          </li>
        )}
        {data?.items.map((it) => (
          <li key={it.path} className={`item ${selected?.has(it.path) ? 'selected' : ''}`}
            onClick={() => (selected ? toggle(it) : openItem(it))}>
            {selected && <input type="checkbox" readOnly checked={selected.has(it.path)} className="check" />}
            <span className={`item-icon k-${it.kind}`}><Icon name={it.link_outside ? 'ban' : ICONS[it.kind] || ICONS.other} /></span>
            <span className="item-main">
              <span className="item-name">{it.name}</span>
              <span className="item-meta">{it.is_dir ? fmtDate(it.mtime) : `${fmtSize(it.size)} · ${fmtDate(it.mtime)}`}</span>
            </span>
            {!selected && (
              <button className="icon-btn" aria-label="Ações" onClick={(e) => { e.stopPropagation(); setMenuFor(it) }}><Icon name="dots" /></button>
            )}
          </li>
        ))}
        {data && data.items.length === 0 && <li className="muted pad">Pasta vazia.</li>}
      </ul>
      {data && <p className="muted small pad center">Livre no disco: {fmtSize(data.free)} de {fmtSize(data.total)}</p>}

      {selected ? (
        <div className="action-bar">
          <span>{sel.length} selecionado(s)</span>
          <button disabled={!sel.length} onClick={() => moveTo('move', sel)}>Mover</button>
          <button disabled={!sel.length} onClick={() => moveTo('copy', sel)}>Copiar</button>
          <button disabled={!sel.length} onClick={() => zip(sel)}>Zip</button>
          <button disabled={!sel.length} className="danger" onClick={() => trash(sel)}>Lixeira</button>
        </div>
      ) : (
        <button className="fab" onClick={() => setAddOpen(true)} aria-label="Adicionar"><Icon name="plus" /></button>
      )}

      <input ref={fileInput} type="file" multiple hidden onChange={(e) => onFiles(e.target.files)} />

      {addOpen && (
        <Sheet title="Adicionar" onClose={() => setAddOpen(false)}>
          <SheetButton icon="upload" onClick={() => fileInput.current.click()}>Enviar arquivos</SheetButton>
          <SheetButton icon="folder" onClick={newFolder}>Nova pasta</SheetButton>
        </Sheet>
      )}

      {menuFor && (
        <Sheet title={menuFor.name} onClose={() => setMenuFor(null)}>
          {!menuFor.is_dir && <SheetButton icon="play" onClick={() => { setMenuFor(null); openItem(menuFor) }}>Abrir</SheetButton>}
          {!menuFor.is_dir && <a className="sheet-btn" href={rawUrl(menuFor.path, true)} onClick={() => setMenuFor(null)}><Icon name="download" />Baixar</a>}
          {canConvert(menuFor.name) && (
            <SheetButton icon="palette" onClick={() => { setEditing(menuFor); setMenuFor(null) }}>Converter / recortar imagem</SheetButton>
          )}
          <SheetButton icon="edit" onClick={() => rename(menuFor)}>Renomear</SheetButton>
          <SheetButton icon="move" onClick={() => moveTo('move', [menuFor.path])}>Mover</SheetButton>
          <SheetButton icon="copy" onClick={() => moveTo('copy', [menuFor.path])}>Copiar</SheetButton>
          {menuFor.kind === 'archive'
            ? <SheetButton icon="archive" onClick={() => unzip(menuFor)}>Extrair aqui</SheetButton>
            : <SheetButton icon="archive" onClick={() => zip([menuFor.path])}>Compactar (zip)</SheetButton>}
          <SheetButton icon="trash" danger onClick={() => trash([menuFor.path])}>Mover para a lixeira</SheetButton>
        </Sheet>
      )}

      {picker && (
        <FolderPicker
          title={picker.mode === 'copy' ? 'Copiar para…' : 'Mover para…'}
          initial={path}
          confirmLabel={picker.mode === 'copy' ? 'Copiar aqui' : 'Mover aqui'}
          onPick={doMove}
          onClose={() => setPicker(null)}
        />
      )}

      {viewer && (viewer.kind === 'image'
        ? <ImageViewer item={viewer} onClose={() => setViewer(null)} onEdit={canConvert(viewer.name) ? () => { setEditing(viewer); setViewer(null) } : null} />
        : <Player item={viewer} onClose={() => setViewer(null)} />)}

      {editing && (
        <ImageTool item={editing} onClose={() => setEditing(null)}
          onSaved={(res) => {
            setEditing(null)
            load()
            // Mostra a cópia nova (se ficou nesta pasta).
            if (res.path.slice(0, Math.max(0, res.path.lastIndexOf('/'))) === path) setViewer(res)
          }} />
      )}

      {dialog.element}
    </div>
  )
}

function ImageViewer({ item, onClose, onEdit }) {
  return (
    <div className="player" onClick={onClose}>
      <div className="player-bar" onClick={(e) => e.stopPropagation()}>
        <button className="icon-btn" onClick={onClose} aria-label="Fechar"><Icon name="x" /></button>
        <span className="player-title">{item.name}</span>
        {onEdit && <button className="edit-btn" onClick={onEdit}><Icon name="palette" /> Editar</button>}
        <a className="icon-btn" href={rawUrl(item.path, true)} aria-label="Baixar"><Icon name="download" /></a>
      </div>
      <div className="player-stage"><img src={rawUrl(item.path)} alt={item.name} /></div>
    </div>
  )
}
