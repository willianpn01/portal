import { useState } from 'react'
import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { PROFILE_KEY, currentProfile } from './api'
import { ToastProvider } from './components/ui'
import ProfileGate from './pages/ProfileGate'
import FilesPage from './pages/Files'
import TrashPage from './pages/Trash'
import DownloadsPage from './pages/Downloads'
import GamesPage from './pages/Games'
import MorePage from './pages/More'

const TABS = [
  { to: '/arquivos', label: 'Arquivos', icon: '📁' },
  { to: '/downloads', label: 'Downloads', icon: '⬇️' },
  { to: '/jogos', label: 'Jogos', icon: '🎮' },
  { to: '/mais', label: 'Mais', icon: '☰' },
]

export default function App() {
  const [profile, setProfile] = useState(currentProfile)

  const choose = (p) => {
    if (p) localStorage.setItem(PROFILE_KEY, JSON.stringify(p))
    else localStorage.removeItem(PROFILE_KEY)
    setProfile(p)
  }

  if (!profile) return <ToastProvider><ProfileGate onChoose={choose} /></ToastProvider>

  return (
    <ToastProvider>
      <div className="app">
        <main className="content">
          <Routes>
            <Route path="/" element={<Navigate to="/arquivos" replace />} />
            <Route path="/arquivos" element={<FilesPage />} />
            <Route path="/arquivos/lixeira" element={<TrashPage />} />
            <Route path="/downloads" element={<DownloadsPage />} />
            <Route path="/jogos" element={<GamesPage />} />
            <Route path="/mais" element={<MorePage profile={profile} onChoose={choose} />} />
            <Route path="*" element={<Navigate to="/arquivos" replace />} />
          </Routes>
        </main>
        <nav className="bottom-nav">
          {TABS.map((t) => (
            <NavLink key={t.to} to={t.to} className={({ isActive }) => (isActive ? 'active' : '')}>
              <span className="nav-icon" aria-hidden>{t.icon}</span>
              <span>{t.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </ToastProvider>
  )
}
