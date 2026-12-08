import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import Icon from './Icon'

// Um <audio> único no App: a rádio continua tocando ao trocar de aba.
// Ao abrir o emulador (/play/<id>, página separada) ela para, de propósito.
const RadioCtx = createContext(null)
export const useRadio = () => useContext(RadioCtx)

const VOL_KEY = 'portal.radio.volume'
const LAST_KEY = 'portal.radio.last'
const RETRIES = 3

export function lastStation() {
  try { return JSON.parse(localStorage.getItem(LAST_KEY)) } catch { return null }
}

export function RadioProvider({ children }) {
  const audio = useRef(null)
  const [station, setStation] = useState(null)
  const [status, setStatus] = useState('idle') // idle | loading | playing | paused | retrying | error
  const [message, setMessage] = useState('')
  const [volume, setVolumeState] = useState(() => {
    const v = parseFloat(localStorage.getItem(VOL_KEY))
    return Number.isFinite(v) ? v : 0.8
  })
  const want = useRef(false) // o usuário quer ouvir (para reconectar só nesse caso)
  const retries = useRef(0)
  const retryTimer = useRef(null)
  const stationRef = useRef(null)

  useEffect(() => { if (audio.current) audio.current.volume = volume }, [volume])

  const load = useCallback((st) => {
    const el = audio.current
    clearTimeout(retryTimer.current)
    el.src = st.url
    el.load()
    setStatus(retries.current ? 'retrying' : 'loading')
    el.play().catch((e) => {
      if (e.name === 'NotAllowedError') { want.current = false; setStatus('paused'); setMessage('Toque em ▶ para ouvir.') }
    })
  }, [])

  const play = useCallback((st) => {
    want.current = true
    retries.current = 0
    setMessage('')
    if (st && st.uuid !== stationRef.current?.uuid) {
      stationRef.current = st
      setStation(st)
      localStorage.setItem(LAST_KEY, JSON.stringify(st))
      load(st)
    } else if (stationRef.current) {
      // Rádio ao vivo: ao retomar, volta para o "agora" em vez de tocar o trecho guardado.
      load(stationRef.current)
    }
  }, [load])

  const pause = useCallback(() => {
    want.current = false
    clearTimeout(retryTimer.current)
    audio.current?.pause()
    setStatus((s) => (s === 'idle' ? s : 'paused'))
  }, [])

  const toggle = useCallback(() => (want.current ? pause() : play()), [pause, play])

  const close = useCallback(() => {
    pause()
    const el = audio.current
    el.removeAttribute('src')
    el.load()
    stationRef.current = null
    setStation(null)
    setStatus('idle')
    setMessage('')
    if ('mediaSession' in navigator) navigator.mediaSession.metadata = null
  }, [pause])

  const setVolume = (v) => { setVolumeState(v); localStorage.setItem(VOL_KEY, String(v)) }

  // A estação caiu: tenta reconectar 3 vezes (2 s, 4 s, 6 s) antes de desistir.
  const onFail = useCallback(() => {
    const st = stationRef.current
    if (!want.current || !st) return
    const el = audio.current
    if (el.error?.code === 4 && st.hls) {
      want.current = false
      setStatus('error')
      setMessage('Este navegador não toca estações HLS.')
      return
    }
    if (retries.current >= RETRIES) {
      want.current = false
      setStatus('error')
      setMessage('A estação parou. Tente de novo mais tarde.')
      return
    }
    retries.current += 1
    setStatus('retrying')
    setMessage(`A estação parou. Reconectando (${retries.current}/${RETRIES})…`)
    clearTimeout(retryTimer.current)
    retryTimer.current = setTimeout(() => load(st), 2000 * retries.current)
  }, [load])

  // Media Session: tela de bloqueio e botões do fone.
  useEffect(() => {
    if (!('mediaSession' in navigator) || !station) return
    const art = station.icon ? [{ src: station.icon, sizes: '512x512' }] : []
    try {
      navigator.mediaSession.metadata = new window.MediaMetadata({ title: station.name, artist: 'Rádio · Portal Frieren', artwork: art })
    } catch { /* navegador sem MediaMetadata */ }
    const set = (a, fn) => { try { navigator.mediaSession.setActionHandler(a, fn) } catch { /* ação não suportada */ } }
    set('play', () => play())
    set('pause', () => pause())
    set('stop', () => close())
    return () => ['play', 'pause', 'stop'].forEach((a) => set(a, null))
  }, [station, play, pause, close])

  useEffect(() => {
    if ('mediaSession' in navigator && station) {
      navigator.mediaSession.playbackState = status === 'playing' ? 'playing' : status === 'idle' ? 'none' : 'paused'
    }
  }, [status, station])

  const value = { station, status, message, volume, setVolume, play, pause, toggle, close, playing: status === 'playing' || status === 'loading' || status === 'retrying' }

  return (
    <RadioCtx.Provider value={value}>
      {children}
      <audio ref={audio} preload="none"
        onPlaying={() => { retries.current = 0; setMessage(''); setStatus('playing') }}
        onWaiting={() => want.current && setStatus((s) => (s === 'retrying' ? s : 'loading'))}
        onPause={() => { if (!want.current) setStatus((s) => (s === 'idle' ? s : 'paused')) }}
        onError={onFail}
        onEnded={onFail}
        onStalled={() => {
          // "stalled" sozinho é comum em rede ruim; só reconecta se não voltar em 10 s.
          const el = audio.current
          const t = el.currentTime
          setTimeout(() => { if (want.current && el.currentTime === t && !el.paused) onFail() }, 10000)
        }} />
    </RadioCtx.Provider>
  )
}

export function StationArt({ station, size = 44 }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => setBroken(false), [station?.icon])
  return (
    <span className="radio-art" style={{ width: size, height: size }}>
      {station?.icon && !broken
        ? <img src={station.icon} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
        : <Icon name="radio" />}
    </span>
  )
}

const STATUS_TEXT = { loading: 'Conectando…', playing: 'Ao vivo', paused: 'Pausada', retrying: 'Reconectando…', error: 'Parou' }

export function MiniPlayer() {
  const r = useRadio()
  if (!r.station) return null
  return (
    <section className="mini-player" aria-label="Rádio tocando">
      <StationArt station={r.station} size={40} />
      <span className="mini-name">
        <strong className="ellipsis">{r.station.name}</strong>
        <small className={r.status === 'error' ? 'error-text' : ''}>{r.message || STATUS_TEXT[r.status] || ''}</small>
      </span>
      <button type="button" className="round-button small" onClick={r.toggle} aria-label={r.playing ? 'Pausar rádio' : 'Tocar rádio'}>
        <Icon name={r.playing ? 'pause' : 'play'} />
      </button>
      <button type="button" className="icon-btn" onClick={r.close} aria-label="Fechar rádio"><Icon name="x" /></button>
    </section>
  )
}
