import { useEffect, useState } from 'react'
import Icon from './Icon'

export function relTime(epoch) {
  if (!epoch) return ''
  const s = Date.now() / 1000 - epoch
  if (s < 60) return 'agora'
  if (s < 3600) return `há ${Math.floor(s / 60)} min`
  if (s < 86400) return `há ${Math.floor(s / 3600)} h`
  const d = Math.floor(s / 86400)
  if (d < 7) return d === 1 ? 'ontem' : `há ${d} dias`
  return new Date(epoch * 1000).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })
}

// Imagem de notícia: vem do site de cada notícia (decisão §11.4); some se falhar.
export function NewsImage({ src, className = '' }) {
  const [ok, setOk] = useState(true)
  useEffect(() => setOk(true), [src])
  if (!src || !ok) return null
  return <img className={className} src={src} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={() => setOk(false)} />
}

export function Headline({ item, featured, onOpen }) {
  return (
    <button type="button" className={`headline ${featured ? 'featured' : ''}`} onClick={() => onOpen(item)}>
      <span className="headline-meta"><span>{item.source}</span><small>{relTime(item.published)}</small></span>
      <span className="headline-title"><span>{item.title}</span><Icon name="arrow" /></span>
    </button>
  )
}

// Toque numa notícia: resumo aqui mesmo e botão para o site original (decisão de 2026-12-08).
export function NewsDialog({ item, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="backdrop center" onClick={onClose}>
      <article className="dialog news-dialog" role="dialog" aria-modal="true" aria-labelledby="news-title" onClick={(e) => e.stopPropagation()}>
        <button className="icon-btn dialog-close" onClick={onClose} aria-label="Fechar"><Icon name="x" /></button>
        <NewsImage src={item.image} className="dialog-art" />
        <p className="article-meta">{item.source} · {relTime(item.published)}</p>
        <h2 id="news-title">{item.title}</h2>
        {item.summary ? <p className="article-summary">{item.summary}</p> : <p className="muted small">O feed não trouxe resumo.</p>}
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={onClose}>Fechar</button>
          <a className="btn primary" href={item.link} target="_blank" rel="noopener noreferrer" onClick={onClose}>
            Abrir no site <Icon name="external" />
          </a>
        </div>
      </article>
    </div>
  )
}
