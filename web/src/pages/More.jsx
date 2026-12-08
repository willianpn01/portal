import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Icon from '../components/Icon'
import { useToast } from '../components/ui'
import { ProfileList } from './ProfileGate'

export default function MorePage({ profile, onChoose }) {
  const [yt, setYt] = useState(null)
  const [updating, setUpdating] = useState(false)
  const [updateOut, setUpdateOut] = useState('')
  const toast = useToast()
  const base = location.origin

  useEffect(() => { api('/api/downloads/ytdlp').then(setYt).catch(() => {}) }, [])

  const update = async () => {
    setUpdating(true)
    try {
      const r = await api('/api/downloads/ytdlp/update', { method: 'POST' })
      setYt((y) => ({ ...y, version: r.after, js_runtimes: r.js_runtimes }))
      setUpdateOut(r.output)
      toast(r.ok ? (r.before === r.after ? 'Já estava na versão mais recente' : `Atualizado: ${r.before} → ${r.after}`) : 'A atualização falhou', r.ok ? 'ok' : 'error')
    } catch (e) { toast(e.message, 'error') }
    setUpdating(false)
  }

  return (
    <div className="page">
      <header className="page-head"><div><h1>Mais</h1><p>Outras áreas do Portal</p></div></header>

      <nav className="panel plain more-nav" aria-label="Outras áreas">
        {[['/clima', 'cloud-sun', 'Clima'], ['/noticias', 'news', 'Notícias'], ['/radio', 'radio', 'Rádio'], ['/arquivos/lixeira', 'trash', 'Lixeira']].map(([to, ic, label]) => (
          <Link key={to} className="list-row" to={to}><Icon name={ic} /><span>{label}</span><Icon name="right" /></Link>
        ))}
      </nav>

      <section className="card">
        <h2>Perfil</h2>
        <p className="muted small">Usando como <b>{profile.name}</b>. Perfis separam posição dos vídeos e saves dos jogos.</p>
        <ProfileList onChoose={onChoose} currentId={profile.id} />
      </section>

      <section className="card">
        <h2>yt-dlp</h2>
        {yt ? (
          <p className="small">Versão <b>{yt.version || "?"}</b> · runtime JS: <b>{yt.js_runtimes || "nenhum"}</b> · scripts EJS: <b>{yt.ejs || "ausentes"}</b>
            {!yt.js_runtimes && <span className="error-text"> — o YouTube exige um runtime JS (deno).</span>}</p>
        ) : <p className="muted small">Verificando…</p>}
        <button className="btn" disabled={updating} onClick={update}>{updating ? 'Atualizando… (pode levar 1 min)' : 'Atualizar yt-dlp'}</button>
        {updateOut && <details><summary className="small">Saída</summary><pre>{updateOut}</pre></details>}
      </section>

      <section className="card share-help">
        <h2>Enviar link do celular</h2>
        <p className="small">O Portal roda em HTTP na rede de casa, então ele não aparece sozinho no menu “Compartilhar” (isso exige HTTPS). Três jeitos que funcionam:</p>
        <h3>1. Colar na aba Downloads</h3>
        <p className="small">Compartilhar → <i>Copiar link</i>, abra o Portal e cole. Funciona em qualquer aparelho.</p>
        <h3>2. Android: app “HTTP Shortcuts” (gratuito)</h3>
        <ol className="small">
          <li>Crie um atalho: método <b>POST</b>, URL <code>{base}/api/share</code>.</li>
          <li>Corpo: tipo <i>texto</i>, conteúdo = variável <i>texto compartilhado</i>.</li>
          <li>Em “Trigger &amp; Execution”, ative <i>Mostrar no menu Compartilhar</i>.</li>
        </ol>
        <p className="small">Daí, no YouTube: Compartilhar → HTTP Shortcuts → o vídeo entra na fila.</p>
        <h3>3. iPhone: app Atalhos</h3>
        <ol className="small">
          <li>Novo atalho → ative <i>Mostrar na Folha de Compartilhamento</i> (aceitar URLs e texto).</li>
          <li>Ação <b>Obter Conteúdo do URL</b>: <code>{base}/api/share</code>, método POST, corpo JSON com o campo <code>text</code> = <i>Entrada do Atalho</i>.</li>
        </ol>
        <p className="small">Opções extras (query string ou campos): <code>tipo=audio</code>, <code>res=720</code>, <code>pasta=Downloads/Música</code>, <code>perfil={profile.name}</code>.</p>
        <p className="small">Teste rápido no navegador: <code>{base}/api/share?url=LINK</code></p>
      </section>
    </div>
  )
}
