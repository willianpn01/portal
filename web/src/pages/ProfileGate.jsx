import { useEffect, useState } from 'react'
import { api } from '../api'
import { useToast } from '../components/ui'

const COLORS = ['#4a7a4a', '#5b6fa8', '#a8584a', '#8a5ba8', '#b08a3a', '#3a8a8a']

export function ProfileList({ onChoose, currentId }) {
  const [profiles, setProfiles] = useState(null)
  const [name, setName] = useState('')
  const toast = useToast()
  useEffect(() => { api('/api/profiles').then(setProfiles).catch((e) => toast(e.message, 'error')) }, []) // eslint-disable-line

  const create = async (e) => {
    e.preventDefault()
    try {
      const p = await api('/api/profiles', { method: 'POST', body: { name, color: COLORS[(profiles?.length || 0) % COLORS.length] } })
      onChoose(p)
    } catch (err) { toast(err.message, 'error') }
  }

  return (
    <>
      <div className="profiles">
        {profiles?.map((p) => (
          <button key={p.id} className={`profile ${p.id === currentId ? 'current' : ''}`} onClick={() => onChoose(p)}>
            <span className="avatar" style={{ background: p.color }}>{p.name[0].toUpperCase()}</span>
            <span>{p.name}</span>
          </button>
        ))}
      </div>
      <form className="row gap pad" onSubmit={create}>
        <input className="grow" placeholder="Novo perfil" value={name} onChange={(e) => setName(e.target.value)} maxLength={40} required />
        <button className="btn primary">Criar</button>
      </form>
    </>
  )
}

export default function ProfileGate({ onChoose }) {
  return (
    <div className="gate">
      <h1>Quem está usando?</h1>
      <ProfileList onChoose={onChoose} />
    </div>
  )
}
