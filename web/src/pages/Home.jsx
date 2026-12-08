import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, basename, fmtSize, fmtTime, kindOf } from '../api'
import Icon, { WeatherIcon } from '../components/Icon'
import { Headline, NewsDialog } from '../components/NewsBits'
import PasteLink from '../components/PasteLink'
import Player from '../components/Player'
import { StationArt, lastStation, useRadio } from '../components/Radio'
import { Sheet, useToast } from '../components/ui'
import { fmtTemp, updatedAt, useWeather } from '../components/WeatherData'

const CARD_NAMES = { destaque: 'Destaque (hora, clima e notícias)', atalhos: 'Atalhos', continuar: 'Continuar',
  downloads: 'Downloads', radio: 'Rádio', nyx: 'Nyx (disco e sistema)' }
const joinPt = (xs) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} e ${xs[xs.length - 1]}`)
const DEFAULT_LAYOUT = Object.keys(CARD_NAMES).map((id) => ({ id, visible: true }))

// Chama `fn` a cada `ms` só com a página visível (e logo ao voltar para ela).
function usePolling(fn, ms, enabled = true) {
  const saved = useRef(fn)
  saved.current = fn
  useEffect(() => {
    if (!enabled) return
    const tick = () => document.visibilityState === 'visible' && saved.current()
    const t = setInterval(tick, ms)
    document.addEventListener('visibilitychange', tick)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', tick) }
  }, [ms, enabled])
}

function useNow(ms = 1000 * 30) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), ms); return () => clearInterval(t) }, [ms])
  return now
}

export default function HomePage({ profile }) {
  const [layout, setLayout] = useState(null)
  const [editing, setEditing] = useState(false)
  const [pasting, setPasting] = useState(false)
  const [player, setPlayer] = useState(null)
  const [article, setArticle] = useState(null)
  const [dlTick, setDlTick] = useState(0)
  const toast = useToast()

  useEffect(() => {
    api('/api/home/layout').then((r) => setLayout(r.cards)).catch(() => setLayout(DEFAULT_LAYOUT))
  }, [profile.id])

  const saveLayout = async (cards) => {
    setLayout(cards)
    try { setLayout((await api('/api/home/layout', { method: 'PUT', body: { cards } })).cards) }
    catch (e) { toast(e.message, 'error') }
  }

  const shared = { profile, onPaste: () => setPasting(true), onPlay: setPlayer, onArticle: setArticle, dlTick }
  const CARDS = { destaque: Hero, atalhos: QuickActions, continuar: ContinueCard, downloads: DownloadsCard, radio: RadioCard, nyx: NyxCard }

  return (
    <div className="page home">
      {layout && (
        <div className="dashboard">
          {layout.filter((c) => c.visible).map((c) => {
            const C = CARDS[c.id]
            return C ? <C key={c.id} {...shared} /> : null
          })}
        </div>
      )}
      <div className="home-foot">
        <button type="button" className="btn ghost small on-image" onClick={() => setEditing(true)}>
          <Icon name="sliders" /> Personalizar o Início
        </button>
      </div>

      {editing && <CustomizeSheet layout={layout} onSave={saveLayout} onClose={() => setEditing(false)} />}
      {pasting && <PasteLink onClose={() => setPasting(false)} onQueued={() => setDlTick((n) => n + 1)} />}
      {player && <Player item={player} onClose={() => setPlayer(null)} />}
      {article && <NewsDialog item={article} onClose={() => setArticle(null)} />}
    </div>
  )
}

// ── cartões ─────────────────────────────────────────────────────────────────

function Panel({ id, title, icon, action, className = '', children }) {
  return (
    <section className={`panel ${className}`} aria-labelledby={`card-${id}`}>
      <header className="panel-head">
        <h2 id={`card-${id}`}><Icon name={icon} />{title}</h2>
        {action}
      </header>
      {children}
    </section>
  )
}

function CardError({ children = 'Sem dados agora.' }) {
  return <p className="muted small card-empty"><Icon name="alert" /> {children}</p>
}

function greeting(h) {
  return h < 5 ? 'Boa noite' : h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite'
}

function Hero({ profile, onArticle }) {
  const now = useNow()
  const { weather, failed } = useWeather()
  const [news, setNews] = useState(null)
  const [newsErr, setNewsErr] = useState(false)

  const loadNews = useCallback(() => {
    api('/api/news', { query: { limit: 5, mix: 2 } }).then((r) => { setNews(r); setNewsErr(false) }).catch(() => setNewsErr(true))
  }, [])
  useEffect(() => { loadNews() }, [loadNews])
  usePolling(loadNews, 5 * 60 * 1000)

  const cur = weather?.data?.current
  const items = news?.items || []
  const date = now.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <section className="news-feature wide" aria-labelledby="home-title">
      <div className="hero">
        <div className="hero-copy">
          <p className="hero-date"><time dateTime={now.toISOString()}>{date[0].toUpperCase() + date.slice(1)}</time></p>
          <h1 id="home-title">{greeting(now.getHours())}, {profile.name}</h1>
          <div className="hero-now">
            <span className="hero-clock">{now.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}</span>
            {cur ? (
              <Link to="/clima" className="hero-weather" aria-label={`Clima em ${weather.name}`}>
                <WeatherIcon icon={cur.icon} day={cur.day} />
                <span><b>{fmtTemp(cur.temp)}</b> {cur.desc}<small>{weather.name} · máx. {fmtTemp(cur.max)} mín. {fmtTemp(cur.min)}{cur.rain != null ? ` · chuva ${cur.rain}%` : ''}</small></span>
              </Link>
            ) : (
              <Link to="/clima" className="hero-weather muted-light">
                <Icon name="cloud" /><span>{failed || weather?.ok === false ? 'Clima sem dados agora' : 'Carregando clima…'}</span>
              </Link>
            )}
          </div>
          {weather?.stale && cur && <p className="hero-note">Clima de {updatedAt(weather.fetched_at)} (sem atualização agora)</p>}
          {items[0] && <Headline item={items[0]} featured onOpen={onArticle} />}
        </div>
      </div>
      <div className="news-strip">
        {newsErr ? <CardError>Notícias sem dados agora.</CardError>
          : news && items.length === 0 ? <p className="muted small card-empty">As notícias aparecem depois da primeira atualização dos feeds.</p>
            : (
              <ul className="headlines">
                {items.slice(1, 5).map((it) => <li key={it.id}><Headline item={it} onOpen={onArticle} /></li>)}
              </ul>
            )}
        <Link className="text-link" to="/noticias">Ver todas <Icon name="arrow" /></Link>
      </div>
    </section>
  )
}

function QuickActions({ onPaste }) {
  return (
    <div className="quick-actions wide" aria-label="Atalhos">
      <Link to="/arquivos" className="quick"><Icon name="folder" /> Arquivos</Link>
      <button type="button" className="quick" onClick={onPaste}><Icon name="link" /> Colar link</button>
      <Link to="/jogos" className="quick"><Icon name="game" /> Jogos</Link>
    </div>
  )
}

function MediaThumb({ path, kind }) {
  const [ok, setOk] = useState(true)
  return (
    <span className="thumb">
      {ok ? <img src={`/api/files/thumb?path=${encodeURIComponent(path)}`} alt="" loading="lazy" onError={() => setOk(false)} />
        : <span className="thumb-icon"><Icon name={kind === 'audio' ? 'music' : 'film'} /></span>}
    </span>
  )
}

function ContinueCard({ onPlay }) {
  const [media, setMedia] = useState(null)
  const [games, setGames] = useState(null)
  const [err, setErr] = useState(false)

  useEffect(() => {
    api('/api/files/recent-media', { query: { limit: 6 } })
      .then((rows) => setMedia(rows.filter((r) => r.position > 0).slice(0, 3)))
      .catch(() => setErr(true))
    api('/api/games/recent', { query: { limit: 3 } }).then(setGames).catch(() => setErr(true))
  }, [])

  const empty = media && games && media.length === 0 && games.length === 0
  return (
    <Panel id="continuar" title="Continuar" icon="play" className="continue-panel">
      {err && !media && !games && <CardError />}
      {empty && <p className="muted small card-empty">Nada pela metade. Vídeos pausados e jogos recentes aparecem aqui.</p>}
      <div className="media-list">
        {media?.map((m) => {
          const kind = kindOf(m.path)
          const pct = m.duration ? Math.min(100, (100 * m.position) / m.duration) : 0
          return (
            <button key={m.path} type="button" className="media-row" onClick={() => onPlay({ path: m.path, name: basename(m.path), kind })}>
              <MediaThumb path={m.path} kind={kind} />
              <span className="media-info">
                <small>{kind === 'audio' ? 'Áudio' : 'Vídeo'}</small>
                <strong className="clamp2">{basename(m.path).replace(/\.[^.]+$/, '')}</strong>
                <small>{fmtTime(m.position)}{m.duration ? ` de ${fmtTime(m.duration)}` : ''}</small>
                {pct > 0 && <progress className="meter" value={pct} max="100" aria-label="Progresso">{Math.round(pct)}%</progress>}
              </span>
              <span className="media-go"><Icon name="play" /></span>
            </button>
          )
        })}
        {games?.map((g) => (
          <a key={g.id} className="media-row" href={`/play/${g.id}`}>
            <span className="thumb cover">
              {g.has_cover ? <img src={`/api/games/${g.id}/cover`} alt="" loading="lazy" /> : <span className="thumb-icon"><Icon name="game" /></span>}
            </span>
            <span className="media-info">
              <small>Jogo · {g.platform.toUpperCase().replace('MEGADRIVE', 'Mega Drive')}</small>
              <strong className="clamp2">{g.title}</strong>
              <small>{lastPlayed(g.last_played)}</small>
            </span>
            <span className="media-go"><Icon name="right" /></span>
          </a>
        ))}
      </div>
    </Panel>
  )
}

function lastPlayed(sqlTime) {
  if (!sqlTime) return ''
  const d = new Date(sqlTime.replace(' ', 'T') + 'Z')
  const days = Math.floor((Date.now() - d) / 86400000)
  return days <= 0 ? 'Jogado hoje' : days === 1 ? 'Jogado ontem' : `Jogado há ${days} dias`
}

const DL_STATUS = { queued: 'Na fila', running: 'Baixando', done: 'Concluído', error: 'Erro', cancelled: 'Cancelado' }

function DownloadsCard({ onPaste, dlTick }) {
  const [jobs, setJobs] = useState(null)
  const [err, setErr] = useState(false)
  const load = useCallback(() => api('/api/downloads', { query: { limit: 10 } }).then((j) => { setJobs(j); setErr(false) }).catch(() => setErr(true)), [])
  useEffect(() => { load() }, [load, dlTick])
  const active = jobs?.filter((j) => j.status === 'running' || j.status === 'queued') || []
  usePolling(load, 2000, active.length > 0) // ao vivo só enquanto houver download ativo
  const shown = active.length ? active.slice(0, 3) : (jobs || []).slice(0, 3)

  return (
    <Panel id="downloads" title="Downloads" icon="download" className="download-panel"
      action={<Link className="text-link" to="/downloads">Ver fila <Icon name="arrow" /></Link>}>
      {err && !jobs && <CardError />}
      {jobs && jobs.length === 0 && <p className="muted small card-empty">Nenhum download ainda.</p>}
      {shown.map((j) => (
        j.status === 'running' ? (
          <div key={j.id} className="download-row">
            <div className="split"><strong className="ellipsis">{j.title || j.url}</strong><strong>{Math.round(j.progress || 0)}%</strong></div>
            <progress className="meter" value={j.progress || 0} max="100" aria-label="Progresso do download" />
            <small>Baixando{j.speed ? ` · ${j.speed}` : ''}{j.eta ? ` · faltam ${j.eta}` : ''}</small>
          </div>
        ) : (
          <div key={j.id} className={`download-row pending ${j.status}`}>
            <span><Icon name={j.status === 'done' ? 'check' : j.status === 'error' ? 'alert' : j.status === 'queued' ? 'clock' : 'x'} /></span>
            <div className="ellipsis-box"><strong className="ellipsis">{j.title || j.url}</strong><small>{DL_STATUS[j.status]}</small></div>
          </div>
        )
      ))}
      <button type="button" className="btn small paste-btn" onClick={onPaste}><Icon name="link" /> Colar link</button>
    </Panel>
  )
}

function RadioCard() {
  const r = useRadio()
  const [favs, setFavs] = useState(null)
  useEffect(() => { api('/api/radio/favorites').then(setFavs).catch(() => setFavs([])) }, [])
  const last = lastStation()
  const list = r.station ? [] : (favs?.length ? favs.slice(0, 4) : last ? [last] : [])

  return (
    <Panel id="radio" title="Rádio" icon="radio" className="radio-panel"
      action={<Link className="text-link" to="/radio">Explorar <Icon name="arrow" /></Link>}>
      {r.station && (
        <div className="station">
          <StationArt station={r.station} />
          <div className="station-name"><strong className="ellipsis">{r.station.name}</strong><small>{r.message || (r.playing ? 'Tocando agora' : 'Pausada')}</small></div>
          <button type="button" className="round-button" onClick={r.toggle} aria-label={r.playing ? 'Pausar' : 'Tocar'}><Icon name={r.playing ? 'pause' : 'play'} /></button>
        </div>
      )}
      {list.map((st) => (
        <div key={st.uuid} className="station">
          <StationArt station={st} />
          <div className="station-name"><strong className="ellipsis">{st.name}</strong><small>{favs?.length ? 'Favorita' : 'Última ouvida'}</small></div>
          <button type="button" className="round-button" onClick={() => r.play(st)} aria-label={`Tocar ${st.name}`}><Icon name="play" /></button>
        </div>
      ))}
      {!r.station && favs && list.length === 0 && <p className="muted small card-empty">Escolha uma estação em <Link to="/radio">Rádio</Link>; as favoritas aparecem aqui.</p>}
    </Panel>
  )
}

function fmtUptime(s) {
  if (s == null) return '—'
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600)
  return d ? `${d} d ${h} h` : `${h} h ${Math.floor((s % 3600) / 60)} min`
}

function NyxCard() {
  const [sys, setSys] = useState(null)
  const [err, setErr] = useState(false)
  const load = useCallback(() => api('/api/system').then((s) => { setSys(s); setErr(false) }).catch(() => setErr(true)), [])
  useEffect(() => { load() }, [load])
  usePolling(load, 10000)

  const files = sys?.disks?.[0]
  const others = sys?.disks?.slice(1) || []
  return (
    <Panel id="nyx" title="Nyx" icon="server" className="system-panel"
      action={sys ? <span className="online"><i /> Online</span> : err ? <span className="offline"><i /> Sem resposta</span> : null}>
      {err && !sys && <CardError />}
      {files && (
        <div className={`disk-main ${files.level}`}>
          <div className="split">
            <strong>Disco · {joinPt(files.labels)}</strong>
            <strong>{fmtSize(files.free)} livres</strong>
          </div>
          <progress className={`meter ${files.level}`} value={files.percent} max="100" aria-label="Uso do disco">{files.percent}%</progress>
          <small>{files.percent}% usado de {fmtSize(files.total)}{files.level !== 'ok' && ' — disco quase cheio'}</small>
          {sys.trash.size > 0 && (
            <Link className="text-link" to="/arquivos/lixeira">Lixeira: {fmtSize(sys.trash.size)} para liberar <Icon name="arrow" /></Link>
          )}
        </div>
      )}
      {sys && (
        <dl className="system-metrics">
          {others.map((d) => (
            <div key={d.key} className={d.level}><dt>Disco · {joinPt(d.labels)}</dt><dd>{fmtSize(d.free)} <small>livres · {d.percent}%</small></dd></div>
          ))}
          <div><dt>RAM</dt><dd>{sys.memory ? <>{fmtSize(sys.memory.used)} <small>/ {fmtSize(sys.memory.total)}</small></> : '—'}</dd></div>
          <div><dt>CPU</dt><dd>{sys.cpu.percent ?? '—'}% <small>{sys.cpu.count ? `${sys.cpu.count} núcleos` : ''}</small></dd></div>
          <div><dt>Carga</dt><dd>{sys.load ? sys.load.map((l) => l.toFixed(2)).join(' ') : '—'}</dd></div>
          <div><dt>Ligada há</dt><dd>{fmtUptime(sys.uptime)}</dd></div>
        </dl>
      )}
      {sys?.ytdlp?.old && (
        <p className="warn-line small"><Icon name="alert" /> yt-dlp com {sys.ytdlp.age_days} dias. <Link to="/mais">Atualizar</Link></p>
      )}
    </Panel>
  )
}

// ── personalizar (por perfil) ───────────────────────────────────────────────

function CustomizeSheet({ layout, onSave, onClose }) {
  const [cards, setCards] = useState(layout || DEFAULT_LAYOUT)
  const move = (i, d) => setCards((c) => {
    const n = [...c]
    ;[n[i], n[i + d]] = [n[i + d], n[i]]
    return n
  })
  const toggle = (i) => setCards((c) => c.map((x, j) => (j === i ? { ...x, visible: !x.visible } : x)))
  return (
    <Sheet title="Personalizar o Início" onClose={onClose}>
      <p className="muted small pad-x">Vale só para este perfil. Esconda o que não usa e mude a ordem.</p>
      <ul className="customize">
        {cards.map((c, i) => (
          <li key={c.id} className={c.visible ? '' : 'hidden-card'}>
            <button type="button" className="icon-btn" onClick={() => toggle(i)} aria-label={c.visible ? `Esconder ${CARD_NAMES[c.id]}` : `Mostrar ${CARD_NAMES[c.id]}`} aria-pressed={c.visible}>
              <Icon name={c.visible ? 'eye' : 'eye-off'} />
            </button>
            <span className="grow">{CARD_NAMES[c.id]}</span>
            <button type="button" className="icon-btn" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Subir"><Icon name="chevron-up" /></button>
            <button type="button" className="icon-btn" disabled={i === cards.length - 1} onClick={() => move(i, 1)} aria-label="Descer"><Icon name="chevron-down" /></button>
          </li>
        ))}
      </ul>
      <div className="row gap pad">
        <button type="button" className="btn ghost" onClick={() => setCards(DEFAULT_LAYOUT)}>Padrão</button>
        <button type="button" className="btn primary grow" onClick={() => { onSave(cards); onClose() }}>Salvar</button>
      </div>
    </Sheet>
  )
}
