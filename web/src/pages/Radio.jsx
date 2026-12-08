import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Icon from '../components/Icon'
import { StationArt, useRadio } from '../components/Radio'
import { useToast } from '../components/ui'

// Tags como o radio-browser usa (rótulo em português → tag da API).
const GENRES = [['MPB', 'mpb'], ['Rock', 'rock'], ['Pop', 'pop'], ['Sertanejo', 'sertanejo'], ['Samba', 'samba'],
  ['Jazz', 'jazz'], ['Clássica', 'classical'], ['Notícias', 'news'], ['Gospel', 'gospel'], ['Eletrônica', 'electronic']]

export default function RadioPage() {
  const radio = useRadio()
  const [favs, setFavs] = useState([])
  const [results, setResults] = useState(null)
  const [title, setTitle] = useState('Mais ouvidas no Brasil')
  const [q, setQ] = useState('')
  const [genre, setGenre] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const toast = useToast()

  const loadFavs = useCallback(() => api('/api/radio/favorites').then(setFavs).catch((e) => toast(e.message, 'error')), [toast])
  useEffect(() => { loadFavs() }, [loadFavs])

  const run = useCallback(async (path, query, label) => {
    setLoading(true)
    setError('')
    try {
      setResults(await api(path, { query }))
      setTitle(label)
    } catch (e) {
      setError(e.message)
      setResults([])
    }
    setLoading(false)
  }, [])

  useEffect(() => { run('/api/radio/top', {}, 'Mais ouvidas no Brasil') }, [run])

  const search = (e) => {
    e?.preventDefault()
    if (!q.trim() && !genre) return run('/api/radio/top', {}, 'Mais ouvidas no Brasil')
    const label = [q.trim() && `“${q.trim()}”`, genre && GENRES.find((g) => g[1] === genre)?.[0]].filter(Boolean).join(' · ')
    run('/api/radio/search', { name: q.trim() || undefined, tag: genre || undefined }, `Resultado: ${label}`)
  }

  const pickGenre = (g) => {
    const next = genre === g ? '' : g
    setGenre(next)
    const label = [q.trim() && `“${q.trim()}”`, next && GENRES.find((x) => x[1] === next)?.[0]].filter(Boolean).join(' · ')
    if (!q.trim() && !next) run('/api/radio/top', {}, 'Mais ouvidas no Brasil')
    else run('/api/radio/search', { name: q.trim() || undefined, tag: next || undefined }, `Resultado: ${label}`)
  }

  const favSet = new Set(favs.map((f) => f.uuid))
  const toggleFav = async (st) => {
    try {
      if (favSet.has(st.uuid)) await api(`/api/radio/favorites/${encodeURIComponent(st.uuid)}`, { method: 'DELETE' })
      else await api('/api/radio/favorites', { method: 'POST', body: st })
      loadFavs()
    } catch (e) { toast(e.message, 'error') }
  }
  const moveFav = (i, d) => {
    const uuids = favs.map((f) => f.uuid)
    ;[uuids[i], uuids[i + d]] = [uuids[i + d], uuids[i]]
    api('/api/radio/favorites/order', { method: 'POST', body: { uuids } }).then(loadFavs).catch((e) => toast(e.message, 'error'))
  }

  const row = (st, i, isFavList) => {
    const current = radio.station?.uuid === st.uuid
    const playing = current && radio.playing
    return (
      <li key={st.uuid} className={`station ${current ? 'current' : ''}`}>
        <StationArt station={st} />
        <div className="station-name">
          <strong className="ellipsis">{st.name}</strong>
          <small className="ellipsis">
            {current && radio.message ? radio.message
              : [st.tags, st.codec && `${st.codec}${st.bitrate ? ` ${st.bitrate}k` : ''}`].filter(Boolean).join(' · ') || 'Rádio'}
            {st.hls && <span className="badge" title="Stream HLS: pode não tocar em todo navegador">HLS</span>}
          </small>
        </div>
        {isFavList ? (
          <>
            <button type="button" className="icon-btn hide-narrow" disabled={i === 0} onClick={() => moveFav(i, -1)} aria-label="Subir"><Icon name="chevron-up" /></button>
            <button type="button" className="icon-btn hide-narrow" disabled={i === favs.length - 1} onClick={() => moveFav(i, 1)} aria-label="Descer"><Icon name="chevron-down" /></button>
          </>
        ) : null}
        <button type="button" className={`icon-btn fav ${favSet.has(st.uuid) ? 'on' : ''}`} onClick={() => toggleFav(st)}
          aria-pressed={favSet.has(st.uuid)} aria-label={favSet.has(st.uuid) ? `Tirar ${st.name} das favoritas` : `Favoritar ${st.name}`}>
          <Icon name={favSet.has(st.uuid) ? 'heart-on' : 'heart'} />
        </button>
        <button type="button" className="round-button" onClick={() => (current ? radio.toggle() : radio.play(st))} aria-label={playing ? `Pausar ${st.name}` : `Tocar ${st.name}`}>
          <Icon name={playing ? 'pause' : 'play'} />
        </button>
      </li>
    )
  }

  return (
    <div className="page">
      <header className="page-head">
        <div><h1>Rádio</h1><p>Toca direto do celular e continua ao trocar de aba</p></div>
      </header>

      {radio.station && (
        <section className="panel now-playing">
          <StationArt station={radio.station} size={56} />
          <div className="station-name">
            <small>{radio.playing ? 'Tocando agora' : 'Pausada'}</small>
            <strong>{radio.station.name}</strong>
            {radio.message && <small className={radio.status === 'error' ? 'error-text' : ''}>{radio.message}</small>}
          </div>
          <label className="volume" aria-label="Volume">
            <Icon name="volume" />
            <input type="range" min="0" max="1" step="0.05" value={radio.volume} onChange={(e) => radio.setVolume(Number(e.target.value))} />
          </label>
          <button type="button" className="round-button big" onClick={radio.toggle} aria-label={radio.playing ? 'Pausar' : 'Tocar'}>
            <Icon name={radio.playing ? 'pause' : 'play'} />
          </button>
        </section>
      )}

      <section className="panel" aria-labelledby="favs">
        <h2 id="favs"><Icon name="heart" /> Favoritas</h2>
        {favs.length === 0
          ? <p className="muted small">Toque no coração de uma estação para guardá-la aqui. A favorita toca mesmo se o catálogo cair.</p>
          : <ul className="station-list">{favs.map((st, i) => row(st, i, true))}</ul>}
      </section>

      <section className="panel" aria-labelledby="busca">
        <h2 id="busca"><Icon name="search" /> Procurar</h2>
        <form className="search-row" onSubmit={search} role="search">
          <input type="search" placeholder="Nome da rádio" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Nome da rádio" />
          <button className="btn primary" disabled={loading}>Buscar</button>
        </form>
        <div className="chips flush tabs-scroll">
          {GENRES.map(([label, tag]) => (
            <button key={tag} type="button" className={genre === tag ? 'on' : ''} aria-pressed={genre === tag} onClick={() => pickGenre(tag)}>{label}</button>
          ))}
        </div>
        <h3>{title}</h3>
        {loading && <p className="muted small">Procurando…</p>}
        {error && <p className="error-text small">{error}</p>}
        {!loading && results?.length === 0 && !error && <p className="muted small">Nenhuma estação encontrada.</p>}
        {!loading && results?.length > 0 && <ul className="station-list">{results.map((st, i) => row(st, i, false))}</ul>}
        <p className="credit small">Catálogo: radio-browser.info</p>
      </section>
    </div>
  )
}
