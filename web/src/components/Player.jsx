import { useEffect, useRef, useState } from 'react'
import { api, basename, fmtTime, rawUrl } from '../api'
import Icon from './Icon'
import { useRadio } from './Radio'

// Player de vídeo/áudio em tela cheia que lembra a posição (por perfil).
export default function Player({ item, onClose }) {
  const ref = useRef(null)
  const lastSaved = useRef(0)
  const [resumed, setResumed] = useState(null)
  const isVideo = item.kind === 'video'
  const radio = useRadio()

  // Vídeo/áudio do portal tem som próprio: pausa a rádio ao abrir.
  useEffect(() => { if (radio?.playing) radio.pause() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const save = (keepalive = false) => {
    const el = ref.current
    if (!el || !el.duration || Number.isNaN(el.duration)) return
    // Perto do fim conta como terminado: volta ao começo na próxima vez.
    const pos = el.duration - el.currentTime < 10 ? 0 : el.currentTime
    lastSaved.current = Date.now()
    api('/api/files/position', { method: 'PUT', keepalive, body: { path: item.path, position: pos, duration: el.duration } }).catch(() => {})
  }

  useEffect(() => {
    const onHide = () => document.visibilityState === 'hidden' && save(true)
    document.addEventListener('visibilitychange', onHide)
    return () => { document.removeEventListener('visibilitychange', onHide); save(true) }
  }, [item.path]) // eslint-disable-line react-hooks/exhaustive-deps

  const onLoaded = async () => {
    try {
      const { position } = await api('/api/files/position', { query: { path: item.path } })
      const el = ref.current
      if (el && position > 5 && position < el.duration - 5) {
        el.currentTime = position
        setResumed(position)
        setTimeout(() => setResumed(null), 6000)
      }
    } catch { /* sem posição salva */ }
    ref.current?.play().catch(() => {})
  }

  const onTime = () => { if (Date.now() - lastSaved.current > 5000) save() }

  const restart = () => { ref.current.currentTime = 0; setResumed(null) }

  return (
    <div className="player">
      <div className="player-bar">
        <button className="icon-btn" onClick={onClose} aria-label="Fechar"><Icon name="x" /></button>
        <span className="player-title">{basename(item.path)}</span>
        <a className="icon-btn" href={rawUrl(item.path, true)} aria-label="Baixar"><Icon name="download" /></a>
      </div>
      <div className={`player-stage ${isVideo ? '' : 'audio'}`}>
        {!isVideo && <div className="audio-art"><Icon name="music" /></div>}
        {isVideo ? (
          <video ref={ref} src={rawUrl(item.path)} controls playsInline preload="metadata"
            onLoadedMetadata={onLoaded} onTimeUpdate={onTime} onPause={() => save()} />
        ) : (
          <audio ref={ref} src={rawUrl(item.path)} controls preload="metadata"
            onLoadedMetadata={onLoaded} onTimeUpdate={onTime} onPause={() => save()} />
        )}
        {resumed != null && (
          <div className="resume-pill">
            Retomado em {fmtTime(resumed)} · <button onClick={restart}>Recomeçar</button>
          </div>
        )}
      </div>
    </div>
  )
}
