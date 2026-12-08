import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, basename, dirname } from '../api'
import FolderPicker from '../components/FolderPicker'
import Icon from '../components/Icon'
import { ProgressBar, useToast } from '../components/ui'

const RES = [['', 'Melhor'], ['2160', '4K'], ['1440', '1440p'], ['1080', '1080p'], ['720', '720p'], ['480', '480p'], ['360', '360p']]
const STATUS = { queued: 'Na fila', running: 'Baixando', done: 'Concluído', error: 'Erro', cancelled: 'Cancelado' }
const PREFS = 'portal.dl.prefs'

export function loadPrefs() {
  try { return { kind: 'video', res: '1080', subfolder: 'Downloads', ...JSON.parse(localStorage.getItem(PREFS)) } }
  catch { return { kind: 'video', res: '1080', subfolder: 'Downloads' } }
}

export default function DownloadsPage() {
  const [prefs, setPrefs] = useState(loadPrefs)
  const [urls, setUrls] = useState('')
  const [playlist, setPlaylist] = useState(false)
  const [subtitles, setSubtitles] = useState(false)
  const [jobs, setJobs] = useState([])
  const [picking, setPicking] = useState(false)
  const [busy, setBusy] = useState(false)
  const toast = useToast()

  const setPref = (k, v) => setPrefs((p) => { const n = { ...p, [k]: v }; localStorage.setItem(PREFS, JSON.stringify(n)); return n })

  const load = useCallback(() => api('/api/downloads').then(setJobs).catch(() => {}), [])
  const active = jobs.some((j) => j.status === 'queued' || j.status === 'running')

  useEffect(() => {
    load()
    const t = setInterval(load, active ? 1000 : 5000)
    return () => clearInterval(t)
  }, [load, active])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const r = await api('/api/downloads', {
        method: 'POST',
        body: { urls, kind: prefs.kind, max_height: prefs.kind === 'video' && prefs.res ? Number(prefs.res) : null, playlist, subtitles, subfolder: prefs.subfolder },
      })
      toast(`${r.ids.length} na fila`)
      setUrls('')
      load()
    } catch (err) {
      toast(err.message, 'error')
    }
    setBusy(false)
  }

  const act = (j, what) =>
    api(what === 'forget' ? `/api/downloads/${j.id}` : `/api/downloads/${j.id}/${what}`, { method: what === 'forget' ? 'DELETE' : 'POST' })
      .then(load).catch((e) => toast(e.message, 'error'))

  return (
    <div className="page">
      <header className="page-head"><div><h1>Downloads</h1><p>Fila e histórico</p></div></header>

      <form className="card form" onSubmit={submit}>
        <textarea rows={3} placeholder="Cole um ou mais links (um por linha)" value={urls} onChange={(e) => setUrls(e.target.value)} required />
        <div className="segmented">
          {[['video', 'film', 'Vídeo'], ['audio', 'music', 'Áudio (mp3)']].map(([k, ic, l]) => (
            <button type="button" key={k} className={prefs.kind === k ? 'on' : ''} onClick={() => setPref('kind', k)}><Icon name={ic} /> {l}</button>
          ))}
        </div>
        {prefs.kind === 'video' && (
          <label className="field">Resolução máxima
            <select value={prefs.res} onChange={(e) => setPref('res', e.target.value)}>
              {RES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        )}
        <button type="button" className="field folder-field" onClick={() => setPicking(true)}>
          <span>Salvar em</span><span className="ellipsis"><Icon name="folder" /> {prefs.subfolder || 'Portal (raiz)'}</span>
        </button>
        <label className="check-row"><input type="checkbox" checked={playlist} onChange={(e) => setPlaylist(e.target.checked)} /> Baixar a playlist inteira</label>
        {prefs.kind === 'video' && (
          <label className="check-row"><input type="checkbox" checked={subtitles} onChange={(e) => setSubtitles(e.target.checked)} /> Legendas (pt/en)</label>
        )}
        <button className="btn primary big" disabled={busy}>{busy ? 'Enviando…' : 'Baixar'}</button>
      </form>

      <ul className="jobs">
        {jobs.length === 0 && <li className="muted pad">Nenhum download ainda.</li>}
        {jobs.map((j) => <Job key={j.id} job={j} onAct={(w) => act(j, w)} />)}
      </ul>

      {picking && (
        <FolderPicker title="Salvar downloads em…" initial={prefs.subfolder}
          onPick={(p) => { setPref('subfolder', p); setPicking(false) }} onClose={() => setPicking(false)} />
      )}
    </div>
  )
}

function Job({ job, onAct }) {
  const [showError, setShowError] = useState(false)
  const running = job.status === 'running' || job.status === 'queued'
  return (
    <li className={`card job ${job.status}`}>
      <div className="job-head">
        <span className={`chip ${job.status}`}>{STATUS[job.status]}</span>
        <span className="muted small">{job.kind === 'audio' ? 'áudio' : job.max_height ? `≤${job.max_height}p` : 'vídeo'}{job.playlist ? ' · playlist' : ''}</span>
      </div>
      <div className="job-title">{job.title || job.url}</div>
      {job.title && <div className="muted small ellipsis">{job.url}</div>}
      {job.status === 'running' && (
        <>
          <ProgressBar value={job.progress} />
          <div className="muted small">{job.progress?.toFixed(0)}% {job.speed && `· ${job.speed}`} {job.eta && `· faltam ${job.eta}`}</div>
        </>
      )}
      {job.files.length > 0 && (
        <ul className="job-files">
          {job.files.slice(0, 5).map((f) => (
            <li key={f}><Link to={`/arquivos?p=${encodeURIComponent(dirname(f))}&open=${encodeURIComponent(f)}`}><Icon name="play" /> {basename(f)}</Link></li>
          ))}
          {job.files.length > 5 && <li className="muted small">e mais {job.files.length - 5}… <Link to={`/arquivos?p=${encodeURIComponent(dirname(job.files[0]))}`}>abrir pasta</Link></li>}
        </ul>
      )}
      {job.error && (
        <div className="job-error">
          <button className="link" onClick={() => setShowError(!showError)}>{job.status === 'done' ? 'Alguns itens falharam' : 'Ver erro'} {showError ? '▴' : '▾'}</button>
          {(showError || job.status === 'error') && <pre>{job.error}</pre>}
        </div>
      )}
      <div className="row gap">
        {running && <button className="btn danger small" onClick={() => onAct('cancel')}>Cancelar</button>}
        {(job.status === 'error' || job.status === 'cancelled') && <button className="btn small" onClick={() => onAct('retry')}>Tentar de novo</button>}
        {!running && <button className="btn ghost small" onClick={() => onAct('forget')}>Remover do histórico</button>}
      </div>
    </li>
  )
}
