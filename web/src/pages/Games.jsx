import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import Icon from '../components/Icon'
import { useToast } from '../components/ui'

const VIEWS = [['all', 'Todos'], ['fav', 'Favoritos'], ['recent', 'Recentes']]
const SHORT = { snes: 'SNES', megadrive: 'Mega Drive', nes: 'NES', gb: 'GB', gbc: 'GBC', gba: 'GBA' }
const PAGE = 60
const PREFS = 'portal.games.prefs'

const norm = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

function loadPrefs() {
  try { return { view: 'all', platform: '', ...JSON.parse(sessionStorage.getItem(PREFS)) } } catch { return { view: 'all', platform: '' } }
}

export default function GamesPage() {
  const [games, setGames] = useState(null)
  const [platforms, setPlatforms] = useState([])
  const [prefs, setPrefsState] = useState(loadPrefs)
  const [q, setQ] = useState('')
  const [shown, setShown] = useState(PAGE)
  const [scanning, setScanning] = useState(false)
  const sentinel = useRef(null)
  const toast = useToast()

  const setPref = (k, v) => setPrefsState((p) => { const n = { ...p, [k]: v }; sessionStorage.setItem(PREFS, JSON.stringify(n)); return n })

  const load = () => Promise.all([
    api('/api/games').then(setGames),
    api('/api/games/platforms').then(setPlatforms),
  ]).catch((e) => toast(e.message, 'error'))

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const list = useMemo(() => {
    if (!games) return []
    const words = norm(q).split(/\s+/).filter(Boolean)
    let out = games.filter((g) =>
      (!prefs.platform || g.platform === prefs.platform) &&
      (prefs.view !== 'fav' || g.favorite) &&
      (prefs.view !== 'recent' || g.last_played) &&
      words.every((w) => norm(g.title).includes(w)))
    if (prefs.view === 'recent') out = [...out].sort((a, b) => (b.last_played || '').localeCompare(a.last_played || ''))
    return out
  }, [games, q, prefs])

  useEffect(() => { setShown(PAGE) }, [q, prefs])

  // Rolagem infinita: renderiza aos poucos (mais de mil capas de uma vez pesa no celular).
  useEffect(() => {
    const el = sentinel.current
    if (!el) return
    const io = new IntersectionObserver((entries) => entries[0].isIntersecting && setShown((n) => n + PAGE), { rootMargin: '600px' })
    io.observe(el)
    return () => io.disconnect()
  }, [list.length, shown])

  const toggleFav = async (g, e) => {
    e.stopPropagation()
    const value = !g.favorite
    setGames((gs) => gs.map((x) => (x.id === g.id ? { ...x, favorite: value } : x)))
    try { await api(`/api/games/${g.id}/favorite`, { method: 'POST', query: { value } }) }
    catch (err) { toast(err.message, 'error'); load() }
  }

  const rescan = async () => {
    setScanning(true)
    try {
      const r = await api('/api/games/scan', { method: 'POST' })
      toast(r.ok ? `${r.total} jogos (${r.added} novos${r.missing ? `, ${r.missing} ausentes` : ''})` : r.message, r.ok ? 'ok' : 'error')
      load()
    } catch (e) { toast(e.message, 'error') }
    setScanning(false)
  }

  return (
    <div className="page">
      <header className="topbar">
        <input className="grow search" type="search" placeholder="Buscar jogo" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="icon-btn" onClick={rescan} disabled={scanning} aria-label="Atualizar biblioteca"><Icon name="refresh" className={scanning ? 'spin' : ''} /></button>
      </header>

      <div className="chips">
        {VIEWS.map(([k, l]) => (
          <button key={k} className={prefs.view === k ? 'on' : ''} onClick={() => setPref('view', k)}>{l}</button>
        ))}
      </div>
      {platforms.length > 1 && (
        <div className="chips">
          <button className={!prefs.platform ? 'on' : ''} onClick={() => setPref('platform', '')}>Todas</button>
          {platforms.map((p) => (
            <button key={p.slug} className={prefs.platform === p.slug ? 'on' : ''} onClick={() => setPref('platform', p.slug)}>
              {SHORT[p.slug] || p.name} <span className="muted">{p.count}</span>
            </button>
          ))}
        </div>
      )}

      {games && list.length === 0 && (
        <p className="muted pad center">
          {games.length === 0 ? 'Biblioteca vazia. Toque em atualizar (↻) para procurar as ROMs.'
            : prefs.view === 'fav' ? 'Nenhum favorito ainda. Toque na estrela de um jogo.'
              : prefs.view === 'recent' ? 'Nenhum jogo jogado ainda com este perfil.' : 'Nada encontrado.'}
        </p>
      )}

      <ul className="game-grid">
        {list.slice(0, shown).map((g) => (
          <li key={g.id} className={`game ${g.missing ? 'missing' : ''}`}
            onClick={() => (g.missing ? toast('Arquivo da ROM não encontrado no disco.', 'error') : (location.href = `/play/${g.id}`))}>
            <div className="game-cover">
              {g.has_cover
                ? <img src={`/api/games/${g.id}/cover`} alt="" loading="lazy" decoding="async" />
                : <span className="game-nocover">{g.title.slice(0, 1)}</span>}
              <span className="game-plat">{SHORT[g.platform]}</span>
              <button className={`game-fav ${g.favorite ? 'on' : ''}`} onClick={(e) => toggleFav(g, e)} aria-label={g.favorite ? 'Tirar dos favoritos' : 'Favoritar'}>
                <Icon name={g.favorite ? 'star-on' : 'star'} />
              </button>
            </div>
            <span className="game-title">{g.title}</span>
          </li>
        ))}
      </ul>
      {shown < list.length && <div ref={sentinel} className="pad center muted">Carregando…</div>}
      {games && list.length > 0 && <p className="muted small center pad">{list.length} jogo(s)</p>}
    </div>
  )
}
