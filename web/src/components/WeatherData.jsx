import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api } from '../api'

// Um pedido de clima compartilhado pela barra do topo, pelo Início e pela página Clima.
const WeatherCtx = createContext(null)
export const useWeather = () => useContext(WeatherCtx)

const CITY_KEY = 'portal.weather.city'
const POLL_MS = 15 * 60 * 1000 // o servidor guarda 30 min; isto só pega o dado novo

export function WeatherProvider({ children }) {
  const [cities, setCities] = useState([])
  const [city, setCityState] = useState(() => localStorage.getItem(CITY_KEY) || '')
  const [weather, setWeather] = useState(null) // resposta de /api/weather
  const [failed, setFailed] = useState(false)

  const load = useCallback(() => {
    api('/api/weather', { query: { city: city || undefined } })
      .then((w) => { setWeather(w); setFailed(false) })
      .catch((e) => {
        if (e.status === 404 && city) { localStorage.removeItem(CITY_KEY); setCityState('') } // cidade saiu do config
        else setFailed(true)
      })
  }, [city])

  useEffect(() => { api('/api/weather/cities').then(setCities).catch(() => {}) }, [])
  useEffect(() => {
    load()
    const t = setInterval(() => document.visibilityState === 'visible' && load(), POLL_MS)
    const onVis = () => document.visibilityState === 'visible' && load()
    document.addEventListener('visibilitychange', onVis)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', onVis) }
  }, [load])

  const setCity = (id) => { localStorage.setItem(CITY_KEY, id); setCityState(id); setWeather(null) }

  return (
    <WeatherCtx.Provider value={{ cities, city: weather?.city || city, setCity, weather, failed, reload: load }}>
      {children}
    </WeatherCtx.Provider>
  )
}

export const fmtTemp = (t) => (t == null ? '—' : `${Math.round(t)}°`)

export function fmtClock(iso) {
  if (!iso) return '—'
  return iso.slice(11, 16)
}

export function updatedAt(epoch) {
  if (!epoch) return ''
  return new Date(epoch * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
}
