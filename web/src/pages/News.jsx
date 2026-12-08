import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Icon from '../components/Icon'
import { NewsDialog, NewsImage, relTime } from '../components/NewsBits'
import { Sheet, useDialog, useToast } from '../components/ui'

const PAGE = 30

export default function NewsPage() {
  const [feeds, setFeeds] = useState([])
  const [tab, setTab] = useState(null) // null = Todas
  const [items, setItems] = useState(null)
  const [meta, setMeta] = useState(null)
  const [more, setMore] = useState(false)
  const [error, setError] = useState('')
  const [article, setArticle] = useState(null)
  const [managing, setManaging] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const toast = useToast()

  const loadFeeds = useCallback(() => api('/api/news/feeds').then(setFeeds).catch(() => {}), [])

  const load = useCallback((offset = 0) => {
    api('/api/news', { query: { limit: PAGE, offset, feed: tab ?? undefined } })
      .then((r) => {
        setItems((old) => (offset ? [...(old || []), ...r.items] : r.items))
        setMore(r.items.length === PAGE)
        setMeta(r)
        setError('')
      })
      .catch((e) => setError(e.message))
  }, [tab])

  useEffect(() => { loadFeeds() }, [loadFeeds])
  useEffect(() => { setItems(null); load(0) }, [load])

  const refresh = async () => {
    setRefreshing(true)
    try {
      const r = await api('/api/news/refresh', { method: 'POST' })
      const bad = r.feeds.filter((f) => !f.ok)
      toast(bad.length ? `${bad.length} feed(s) com erro (veja em Gerenciar)` : 'Notícias atualizadas', bad.length ? 'error' : 'ok')
    } catch (e) { toast(e.message, 'error') }
    setRefreshing(false)
    loadFeeds()
    load(0)
  }

  const active = feeds.filter((f) => f.active)

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Notícias</h1>
          <p>{meta?.updated_at ? `Atualizado ${relTime(meta.updated_at)}` : 'Ainda não atualizado'}</p>
        </div>
        <div className="row">
          <button type="button" className="icon-btn on-image" onClick={refresh} disabled={refreshing} aria-label="Atualizar agora">
            <Icon name="refresh" className={refreshing ? 'spin' : ''} />
          </button>
          <button type="button" className="icon-btn on-image" onClick={() => setManaging(true)} aria-label="Gerenciar feeds"><Icon name="sliders" /></button>
        </div>
      </header>

      <div className="chips flush tabs-scroll" role="tablist" aria-label="Fonte">
        <button role="tab" aria-selected={tab === null} className={tab === null ? 'on' : ''} onClick={() => setTab(null)}>Todas</button>
        {active.map((f) => (
          <button key={f.id} role="tab" aria-selected={tab === f.id} className={tab === f.id ? 'on' : ''} onClick={() => setTab(f.id)}>
            {f.label}{f.last_error ? ' ⚠' : ''}
          </button>
        ))}
      </div>

      {error && <section className="panel"><p className="error-text">{error}</p></section>}
      {items && items.length === 0 && (
        <section className="panel"><p className="muted">Nenhuma notícia ainda. {meta?.tried_at ? 'Os feeds não responderam; veja em Gerenciar.' : 'Toque em atualizar.'}</p></section>
      )}

      <ul className="news-list">
        {items?.map((it) => (
          <li key={it.id}>
            <button type="button" className="news-card" onClick={() => setArticle(it)}>
              <span className="news-text">
                <span className="headline-meta"><span>{it.source}</span><small>{relTime(it.published)}</small></span>
                <strong>{it.title}</strong>
                {it.summary && <span className="clamp2 muted small">{it.summary}</span>}
              </span>
              <NewsImage src={it.image} className="news-thumb" />
            </button>
          </li>
        ))}
      </ul>
      {more && <div className="center pad"><button className="btn" onClick={() => load(items.length)}>Carregar mais</button></div>}

      {article && <NewsDialog item={article} onClose={() => setArticle(null)} />}
      {managing && <ManageFeeds feeds={feeds} onChange={() => { loadFeeds(); load(0) }} onClose={() => setManaging(false)} />}
    </div>
  )
}

function ManageFeeds({ feeds, onChange, onClose }) {
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const dialog = useDialog()
  const toast = useToast()

  const add = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const f = await api('/api/news/feeds', { method: 'POST', body: { url: url.trim() } })
      toast(`“${f.label}” adicionado (${f.items} notícias)`)
      setUrl('')
      onChange()
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  const patch = (f, body) => api(`/api/news/feeds/${f.id}`, { method: 'PATCH', body }).then(onChange).catch((e) => toast(e.message, 'error'))

  const move = (i, d) => {
    const ids = feeds.map((f) => f.id)
    ;[ids[i], ids[i + d]] = [ids[i + d], ids[i]]
    api('/api/news/feeds/order', { method: 'POST', body: { ids } }).then(onChange).catch((e) => toast(e.message, 'error'))
  }

  const remove = async (f) => {
    if (!(await dialog.confirm(`Remover o feed “${f.label}”? As notícias guardadas dele saem junto.`, { okLabel: 'Remover', danger: true }))) return
    api(`/api/news/feeds/${f.id}`, { method: 'DELETE' }).then(onChange).catch((e) => toast(e.message, 'error'))
  }

  return (
    <Sheet title="Gerenciar feeds" onClose={onClose}>
      <ul className="customize">
        {feeds.map((f, i) => (
          <li key={f.id} className={f.active ? '' : 'hidden-card'}>
            <button type="button" className="icon-btn" onClick={() => patch(f, { active: !f.active })} aria-pressed={f.active}
              aria-label={f.active ? `Desativar ${f.label}` : `Ativar ${f.label}`}><Icon name={f.active ? 'eye' : 'eye-off'} /></button>
            <span className="grow feed-info">
              <strong>{f.label}</strong>
              <small className={f.last_error ? 'error-text' : 'muted'}>
                {f.last_error ? `Erro: ${f.last_error}` : f.last_ok ? `${f.items} notícias · ok ${relTime(f.last_ok)}` : 'Ainda não atualizado'}
              </small>
            </span>
            <button type="button" className="icon-btn" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Subir"><Icon name="chevron-up" /></button>
            <button type="button" className="icon-btn" disabled={i === feeds.length - 1} onClick={() => move(i, 1)} aria-label="Descer"><Icon name="chevron-down" /></button>
            <button type="button" className="icon-btn danger" onClick={() => remove(f)} aria-label={`Remover ${f.label}`}><Icon name="trash" /></button>
          </li>
        ))}
      </ul>
      <form className="pad form" onSubmit={add}>
        <label className="field">Adicionar feed (RSS ou Atom)
          <input type="url" inputMode="url" placeholder="https://site.com/feed" value={url} onChange={(e) => setUrl(e.target.value)} required />
        </label>
        {error && <p className="error-text small" role="alert">{error}</p>}
        <button className="btn primary" disabled={busy}>{busy ? 'Testando o feed…' : 'Testar e adicionar'}</button>
      </form>
      {dialog.element}
    </Sheet>
  )
}
