import { useState } from 'react'
import { Link, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { PROFILE_KEY, currentProfile } from './api'
import Icon, { WeatherIcon } from './components/Icon'
import { MiniPlayer, RadioProvider, useRadio } from './components/Radio'
import { Sheet, ToastProvider } from './components/ui'
import { WeatherProvider, fmtTemp, useWeather } from './components/WeatherData'
import ProfileGate, { ProfileList } from './pages/ProfileGate'
import HomePage from './pages/Home'
import FilesPage from './pages/Files'
import TrashPage from './pages/Trash'
import DownloadsPage from './pages/Downloads'
import GamesPage from './pages/Games'
import MorePage from './pages/More'
import WeatherPage from './pages/Weather'
import NewsPage from './pages/News'
import RadioPage from './pages/Radio'

const MAIN = [
  { to: '/', label: 'Início', icon: 'home', end: true },
  { to: '/arquivos', label: 'Arquivos', icon: 'folder' },
  { to: '/downloads', label: 'Downloads', icon: 'download' },
  { to: '/jogos', label: 'Jogos', icon: 'game' },
]
const EXTRA = [
  { to: '/clima', label: 'Clima', icon: 'cloud-sun' },
  { to: '/noticias', label: 'Notícias', icon: 'news' },
  { to: '/radio', label: 'Rádio', icon: 'radio' },
  { to: '/mais', label: 'Mais', icon: 'more' },
]
const TITLES = { '/': 'Início', '/arquivos': 'Arquivos', '/arquivos/lixeira': 'Lixeira', '/downloads': 'Downloads', '/jogos': 'Jogos',
  '/clima': 'Clima', '/noticias': 'Notícias', '/radio': 'Rádio', '/mais': 'Mais' }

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
      <RadioProvider>
        <WeatherProvider>
          <Shell profile={profile} choose={choose} />
        </WeatherProvider>
      </RadioProvider>
    </ToastProvider>
  )
}

function NavItem({ to, label, icon, end, className }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-link ${className || ''} ${isActive ? 'active' : ''}`}>
      <Icon name={icon} /><span>{label}</span>
    </NavLink>
  )
}

function Shell({ profile, choose }) {
  const { pathname } = useLocation()
  const radio = useRadio()
  const [profileOpen, setProfileOpen] = useState(false)
  const title = TITLES[pathname] || 'Portal'
  const inMore = ['/clima', '/noticias', '/radio', '/mais'].includes(pathname)

  return (
    <div className={`shell ${radio.station ? 'has-player' : ''}`}>
      <aside className="sidebar">
        <Link className="brand" to="/" aria-label="Portal Frieren, início">
          <span className="brand-icon"><Icon name="brand" /></span>
          <span>Frieren <small>PORTAL DOMÉSTICO</small></span>
        </Link>
        <nav aria-label="Navegação principal">
          <div className="nav-group">{MAIN.map((t) => <NavItem key={t.to} {...t} />)}</div>
          <div className="nav-group secondary">{EXTRA.map((t) => <NavItem key={t.to} {...t} />)}</div>
        </nav>
      </aside>

      <div className="work">
        <header className="appbar">
          <Link to="/" className="mobile-brand" aria-label="Início"><Icon name="brand" /></Link>
          <span className="location">{title}</span>
          <WeatherChip />
          <button className="profile-btn" type="button" onClick={() => setProfileOpen(true)} aria-label={`Perfil ${profile.name}`}>
            <span className="avatar-sm" style={{ background: profile.color }}>{profile.name[0].toUpperCase()}</span>
            <span className="profile-name">{profile.name}</span>
            <Icon name="chevron-down" />
          </button>
        </header>
        <main className="content" id="conteudo">
          <Routes>
            <Route path="/" element={<HomePage profile={profile} />} />
            <Route path="/arquivos" element={<FilesPage />} />
            <Route path="/arquivos/lixeira" element={<TrashPage />} />
            <Route path="/downloads" element={<DownloadsPage />} />
            <Route path="/jogos" element={<GamesPage />} />
            <Route path="/clima" element={<WeatherPage />} />
            <Route path="/noticias" element={<NewsPage />} />
            <Route path="/radio" element={<RadioPage />} />
            <Route path="/mais" element={<MorePage profile={profile} onChoose={choose} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>

      <MiniPlayer />

      <nav className="bottom-nav" aria-label="Navegação principal">
        {MAIN.map((t) => <NavItem key={t.to} {...t} />)}
        <NavItem to="/mais" label="Mais" icon="more" className={inMore ? 'active' : ''} />
      </nav>

      {profileOpen && (
        <Sheet title="Quem está usando?" onClose={() => setProfileOpen(false)}>
          <ProfileList currentId={profile.id} onChoose={(p) => { setProfileOpen(false); choose(p) }} />
        </Sheet>
      )}
    </div>
  )
}

function WeatherChip() {
  const { weather } = useWeather()
  const cur = weather?.data?.current
  if (!cur) return <span className="appbar-spacer" />
  return (
    <Link className="top-weather" to="/clima" aria-label={`Clima em ${weather.name}: ${fmtTemp(cur.temp)}, ${cur.desc}`}>
      <WeatherIcon icon={cur.icon} day={cur.day} /><span>{fmtTemp(cur.temp)}</span>
    </Link>
  )
}
