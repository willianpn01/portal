// Wrapper de fetch: envia o perfil escolhido e devolve o erro legível do backend.
export const PROFILE_KEY = 'portal.profile'

export function currentProfile() {
  try { return JSON.parse(localStorage.getItem(PROFILE_KEY)) } catch { return null }
}

export class ApiError extends Error {
  constructor(status, detail) {
    const msg = typeof detail === 'string' ? detail : detail?.message || `Erro ${status}`
    super(msg)
    this.status = status
    this.detail = detail
  }
  get isConflict() { return this.status === 409 && this.detail?.code === 'exists' }
}

function headers(extra = {}) {
  const p = currentProfile()
  return p ? { 'X-Profile': String(p.id), ...extra } : extra
}

export async function api(path, { method = 'GET', body, query, keepalive } = {}) {
  const url = new URL(path, location.origin)
  if (query) for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null) url.searchParams.set(k, v)
  const res = await fetch(url, {
    method,
    keepalive,
    headers: headers(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const data = res.headers.get('content-type')?.includes('json') ? await res.json() : await res.text()
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? data)
  return data
}

export const rawUrl = (path, download = false) =>
  `/api/files/raw?path=${encodeURIComponent(path)}${download ? '&download=true' : ''}`

// Upload por XHR (precisa de progresso). O corpo é o próprio arquivo.
export function uploadFile(dir, file, { overwrite = false, onProgress } = {}) {
  return new Promise((resolve, reject) => {
    const q = new URLSearchParams({ dir, name: file.name, overwrite })
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', `/api/files/upload?${q}`)
    for (const [k, v] of Object.entries(headers())) xhr.setRequestHeader(k, v)
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total)
    xhr.onload = () => {
      let data
      try { data = JSON.parse(xhr.responseText) } catch { data = xhr.responseText }
      xhr.status < 300 ? resolve(data) : reject(new ApiError(xhr.status, data?.detail ?? data))
    }
    xhr.onerror = () => reject(new ApiError(0, 'Falha de rede no envio.'))
    xhr.send(file)
  })
}

export function fmtSize(n) {
  if (n == null) return ''
  const u = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++ }
  return `${n.toFixed(i && n < 10 ? 1 : 0)} ${u[i]}`
}

export function fmtTime(sec) {
  sec = Math.max(0, Math.floor(sec || 0))
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`
}

export const fmtDate = (ts) => new Date(ts * 1000).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' })

export const dirname = (p) => (p.includes('/') ? p.slice(0, p.lastIndexOf('/')) : '')
export const basename = (p) => p.slice(p.lastIndexOf('/') + 1)

const VIDEO = /\.(mp4|mkv|webm|mov|avi|m4v|ts|flv|wmv|mpg|mpeg|3gp)$/i
const AUDIO = /\.(mp3|m4a|flac|wav|ogg|opus|aac|wma)$/i
export const kindOf = (p) => (VIDEO.test(p) ? 'video' : AUDIO.test(p) ? 'audio' : 'other')
