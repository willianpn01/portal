import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api, basename, dirname, fmtSize, rawUrl } from '../api'
import FolderPicker from './FolderPicker'
import { Sheet, useDialog, useToast } from './ui'

// Extensões que o servidor sabe ler (HEIC e SVG não).
export const CONVERTIBLE = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tif', 'tiff', 'avif']
export const canConvert = (name) => CONVERTIBLE.includes(name.split('.').pop().toLowerCase())

const FORMATS = {
  jpg: { label: 'JPG', lossy: true, hint: 'Fotos. Arquivo pequeno, abre em qualquer lugar. Sem transparência (vira fundo branco).' },
  png: { label: 'PNG', lossy: false, hint: 'Sem perda e com transparência. Bom para prints e desenhos; maior para fotos.' },
  webp: { label: 'WebP', lossy: true, hint: 'Bem menor que JPG com a mesma qualidade. Abre nos navegadores e celulares atuais.' },
  avif: { label: 'AVIF', lossy: true, hint: 'O menor de todos. Pode demorar alguns segundos para converter.' },
}
const RATIOS = [['free', 'Livre'], ['orig', 'Original'], [1, '1:1'], [4 / 3, '4:3'], [3 / 4, '3:4'], [16 / 9, '16:9'], [9 / 16, '9:16']]
const LONG_SIDES = [3840, 2560, 1920, 1280, 1080, 800, 640]
const MIN = 16 // menor recorte, em pixels da imagem

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v))

// Maior recorte centralizado com a proporção pedida.
function centered(W, H, ratio) {
  let w = W, h = Math.round(W / ratio)
  if (h > H) { h = H; w = Math.round(H * ratio) }
  return { x: Math.round((W - w) / 2), y: Math.round((H - h) / 2), w, h }
}

function outputSize(base, size) {
  const { w, h } = base
  if (size.type === 'pct') return { w: Math.max(1, Math.round(w * size.value / 100)), h: Math.max(1, Math.round(h * size.value / 100)) }
  if (size.type === 'long') {
    const k = size.value / Math.max(w, h)
    return k >= 1 ? { w, h } : { w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k)) }
  }
  if (size.type === 'custom') return { w: size.w || 1, h: size.h || 1 }
  return { w, h }
}

export default function ImageTool({ item, onClose, onSaved }) {
  const [info, setInfo] = useState(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState('crop')
  const [crop, setCrop] = useState(null)
  const [ratio, setRatio] = useState('free')
  const [size, setSize] = useState({ type: 'orig' })
  const [lockAspect, setLockAspect] = useState(true)
  const [format, setFormat] = useState('jpg')
  const [quality, setQuality] = useState(85)
  const [saveOpen, setSaveOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const dialog = useDialog()

  useEffect(() => {
    api('/api/files/image/info', { query: { path: item.path } })
      .then((d) => {
        setInfo(d)
        setCrop({ x: 0, y: 0, w: d.width, h: d.height })
        const ext = d.ext === 'jpeg' ? 'jpg' : d.ext
        setFormat(d.formats.includes(ext) ? ext : d.formats.includes('png') ? 'png' : d.formats[0])
      })
      .catch((e) => setError(e.message))
  }, [item.path])

  const base = crop ? { w: crop.w, h: crop.h } : { w: info?.width || 1, h: info?.height || 1 }
  const out = outputSize(base, size)
  const isCropped = info && crop && (crop.x || crop.y || crop.w !== info.width || crop.h !== info.height)
  const ratioValue = ratio === 'free' ? null : ratio === 'orig' ? info.width / info.height : ratio

  const chooseRatio = (r) => {
    setRatio(r)
    if (r === 'free') return
    const value = r === 'orig' ? info.width / info.height : r
    setCrop(centered(info.width, info.height, value))
  }

  const setCustom = (field, raw) => {
    const v = clamp(parseInt(raw, 10) || 0, 0, 16384)
    const k = base.w / base.h
    const cur = size.type === 'custom' ? size : { type: 'custom', ...out }
    const next = { ...cur, [field]: v }
    if (lockAspect && v) {
      if (field === 'w') next.h = Math.max(1, Math.round(v / k))
      else next.w = Math.max(1, Math.round(v * k))
    }
    setSize(next)
  }

  // Ao mudar o recorte, um tamanho "personalizado" travado acompanha a nova proporção.
  useEffect(() => {
    if (size.type === 'custom' && lockAspect && size.w) setSize((s) => ({ ...s, h: Math.max(1, Math.round(s.w * base.h / base.w)) }))
  }, [base.w, base.h]) // eslint-disable-line react-hooks/exhaustive-deps

  const save = async (name, dest) => {
    setSaveOpen(false)
    setBusy(true)
    const body = {
      path: item.path, format, quality, dest, name,
      crop: isCropped ? crop : null,
      ...(size.type === 'orig' ? {} : { width: out.w, height: out.h }),
    }
    try {
      let res
      try {
        res = await api('/api/files/image/convert', { method: 'POST', body })
      } catch (e) {
        if (!e.isConflict) throw e
        const alt = e.detail.suggestion
        setBusy(false)
        if (!(await dialog.confirm(`Já existe “${e.detail.names[0]}”. Salvar como “${alt}”?`, { okLabel: 'Salvar como novo' }))) return
        setBusy(true)
        res = await api('/api/files/image/convert', { method: 'POST', body: { ...body, name: alt } })
      }
      toast(`Cópia salva: ${res.name} (${fmtSize(res.size)})`)
      onSaved(res)
    } catch (e) {
      toast(e.message, 'error')
    }
    setBusy(false)
  }

  const stem = basename(item.path).replace(/\.[^.]+$/, '')

  return (
    <div className="tool">
      <div className="tool-bar">
        <button className="icon-btn" onClick={onClose} aria-label="Fechar">✕</button>
        <span className="tool-title">{basename(item.path)}</span>
      </div>

      <div className="tool-stage">
        {error && <p className="error-text pad">{error}</p>}
        {info && crop && (
          <CropStage src={rawUrl(item.path)} W={info.width} H={info.height} crop={crop} setCrop={setCrop}
            ratio={ratioValue} active={tab === 'crop'} />
        )}
      </div>

      {info && (
        <div className="tool-panel">
          <div className="tool-tabs" role="tablist">
            {[['crop', '✂️ Recortar'], ['size', '📐 Tamanho'], ['format', '🎨 Formato']].map(([k, l]) => (
              <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>
            ))}
          </div>

          {tab === 'crop' && (
            <div className="tool-body">
              <div className="chips flush">
                {RATIOS.map(([k, l]) => (
                  <button key={l} className={ratio === k ? 'on' : ''} onClick={() => chooseRatio(k)}>{l}</button>
                ))}
              </div>
              <p className="muted small">
                {isCropped ? `Recorte: ${crop.w} × ${crop.h}` : 'Arraste os cantos para recortar.'}
                {isCropped && <> · <button className="link" onClick={() => { setRatio('free'); setCrop({ x: 0, y: 0, w: info.width, h: info.height }) }}>sem recorte</button></>}
              </p>
            </div>
          )}

          {tab === 'size' && (
            <div className="tool-body">
              <div className="chips flush">
                <button className={size.type === 'orig' ? 'on' : ''} onClick={() => setSize({ type: 'orig' })}>Original</button>
                {[75, 50, 25].map((p) => (
                  <button key={p} className={size.type === 'pct' && size.value === p ? 'on' : ''} onClick={() => setSize({ type: 'pct', value: p })}>{p}%</button>
                ))}
                {LONG_SIDES.filter((n) => n < Math.max(base.w, base.h)).map((n) => (
                  <button key={n} className={size.type === 'long' && size.value === n ? 'on' : ''} onClick={() => setSize({ type: 'long', value: n })}>{n}px</button>
                ))}
              </div>
              <div className="size-inputs">
                <label>Largura<input type="number" inputMode="numeric" min="1" value={out.w} onChange={(e) => setCustom('w', e.target.value)} /></label>
                <button className={`icon-btn lock ${lockAspect ? 'on' : ''}`} onClick={() => setLockAspect(!lockAspect)}
                  aria-label={lockAspect ? 'Proporção travada' : 'Proporção livre'}>{lockAspect ? '🔗' : '⛓️‍💥'}</button>
                <label>Altura<input type="number" inputMode="numeric" min="1" value={out.h} onChange={(e) => setCustom('h', e.target.value)} /></label>
              </div>
              {(out.w > base.w || out.h > base.h) && <p className="muted small">Ampliar não melhora a nitidez.</p>}
            </div>
          )}

          {tab === 'format' && (
            <div className="tool-body">
              <div className="segmented" style={{ gridTemplateColumns: `repeat(${info.formats.length}, 1fr)` }}>
                {info.formats.map((f) => (
                  <button key={f} className={format === f ? 'on' : ''} onClick={() => setFormat(f)}>{FORMATS[f].label}</button>
                ))}
              </div>
              <p className="muted small">{FORMATS[format].hint}</p>
              {FORMATS[format].lossy && (
                <label className="quality">Qualidade <b>{quality}</b>
                  <input type="range" min="10" max="100" step="1" value={quality} onChange={(e) => setQuality(Number(e.target.value))} />
                </label>
              )}
            </div>
          )}

          <div className="tool-footer">
            <span className="small">
              {info.width}×{info.height} → <b>{out.w}×{out.h}</b> · {FORMATS[format].label}{FORMATS[format].lossy ? ` ${quality}%` : ''}
            </span>
            <button className="btn primary" disabled={busy || !out.w || !out.h} onClick={() => setSaveOpen(true)}>
              {busy ? 'Convertendo…' : 'Salvar cópia'}
            </button>
          </div>
        </div>
      )}

      {saveOpen && (
        <SaveSheet defaultName={`${stem}-editada`} ext={format} dir={dirname(item.path)}
          onSave={save} onClose={() => setSaveOpen(false)} />
      )}
      {busy && <div className="tool-busy"><div className="spinner" />Convertendo…</div>}
      {dialog.element}
    </div>
  )
}

function SaveSheet({ defaultName, ext, dir, onSave, onClose }) {
  const [name, setName] = useState(defaultName)
  const [dest, setDest] = useState(dir)
  const [picking, setPicking] = useState(false)
  if (picking) {
    return <FolderPicker title="Salvar em…" initial={dest} onPick={(p) => { setDest(p); setPicking(false) }} onClose={() => setPicking(false)} />
  }
  return (
    <Sheet title="Salvar cópia" onClose={onClose}>
      <form className="form pad" onSubmit={(e) => { e.preventDefault(); name.trim() && onSave(name.trim(), dest) }}>
        <label className="field">Nome do arquivo novo
          <div className="row gap nowrap">
            <input className="grow" value={name} onChange={(e) => setName(e.target.value)} autoFocus required maxLength={200} />
            <span className="muted">.{ext}</span>
          </div>
        </label>
        <button type="button" className="field folder-field" onClick={() => setPicking(true)}>
          <span>Salvar em</span><span className="ellipsis">📁 {dest || 'Portal (raiz)'}</span>
        </button>
        <p className="muted small">O original não é alterado.</p>
        <button className="btn primary big">Salvar</button>
      </form>
    </Sheet>
  )
}

// ── recorte por toque/mouse ──────────────────────────────────────────────────
function CropStage({ src, W, H, crop, setCrop, ratio, active }) {
  const wrap = useRef(null)
  const [box, setBox] = useState({ w: 0, h: 0 })
  const drag = useRef(null)

  // Encaixa a imagem (proporção W:H) no espaço disponível.
  useLayoutEffect(() => {
    const el = wrap.current
    const fit = () => {
      const r = el.getBoundingClientRect()
      const k = Math.min(r.width / W, r.height / H)
      setBox({ w: Math.floor(W * k), h: Math.floor(H * k) })
    }
    fit()
    const ro = new ResizeObserver(fit)
    ro.observe(el)
    return () => ro.disconnect()
  }, [W, H])

  const scale = box.w / W || 1

  const onDown = (handle) => (e) => {
    e.preventDefault()
    e.stopPropagation()
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { handle, sx: e.clientX, sy: e.clientY, start: { ...crop } }
  }

  const onMove = (e) => {
    const d = drag.current
    if (!d) return
    const dx = (e.clientX - d.sx) / scale
    const dy = (e.clientY - d.sy) / scale
    const s = d.start
    if (d.handle === 'move') {
      setCrop({ ...s, x: Math.round(clamp(s.x + dx, 0, W - s.w)), y: Math.round(clamp(s.y + dy, 0, H - s.h)) })
      return
    }
    // Canto oposto fica parado.
    const left = d.handle.includes('w'), top = d.handle.includes('n')
    const ax = left ? s.x + s.w : s.x
    const ay = top ? s.y + s.h : s.y
    let w = clamp(left ? s.w - dx : s.w + dx, MIN, left ? ax : W - ax)
    let h = clamp(top ? s.h - dy : s.h + dy, MIN, top ? ay : H - ay)
    if (ratio) {
      const maxW = left ? ax : W - ax, maxH = top ? ay : H - ay
      // Segue o eixo que mais mudou e respeita a proporção dentro dos limites.
      if (Math.abs(dx) >= Math.abs(dy)) h = w / ratio
      else w = h * ratio
      if (w > maxW) { w = maxW; h = w / ratio }
      if (h > maxH) { h = maxH; w = h * ratio }
      if (w < MIN || h < MIN) return
    }
    w = Math.round(w); h = Math.round(h)
    setCrop({ x: left ? ax - w : ax, y: top ? ay - h : ay, w, h })
  }

  const onUp = () => { drag.current = null }

  const style = { left: crop.x * scale, top: crop.y * scale, width: crop.w * scale, height: crop.h * scale }
  const cropped = Boolean(crop.x || crop.y || crop.w !== W || crop.h !== H)
  return (
    <div className="crop-wrap" ref={wrap}>
      <div className="crop-stage" style={{ width: box.w, height: box.h }}>
        <img src={src} alt="" draggable={false} />
        {(active || cropped) && (
          // Escurecimento fica numa camada recortada; os cantos ficam livres (área de toque inteira).
          <div className="crop-shade"><div className="crop-hole" style={style} /></div>
        )}
        {active && (
          <div className="crop-rect" style={style} onPointerDown={onDown('move')} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}>
            <i className="third v1" /><i className="third v2" /><i className="third h1" /><i className="third h2" />
            {['nw', 'ne', 'sw', 'se'].map((h) => (
              <span key={h} className={`crop-handle ${h}`} onPointerDown={onDown(h)} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp} />
            ))}
          </div>
        )}
        {!active && cropped && <div className="crop-rect passive" style={style} />}
      </div>
    </div>
  )
}
