import Icon, { WeatherIcon } from '../components/Icon'
import { fmtClock, fmtTemp, updatedAt, useWeather } from '../components/WeatherData'

const DIRS = ['N', 'NE', 'L', 'SE', 'S', 'SO', 'O', 'NO']
const windDir = (deg) => (deg == null ? '' : DIRS[Math.round(deg / 45) % 8])

function dayName(iso, i) {
  if (i === 0) return 'Hoje'
  if (i === 1) return 'Amanhã'
  const d = new Date(`${iso}T12:00:00`)
  const s = d.toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '')
  return s[0].toUpperCase() + s.slice(1)
}

export default function WeatherPage() {
  const { cities, city, setCity, weather, failed, reload } = useWeather()
  const data = weather?.data
  const cur = data?.current

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Clima</h1>
          <p>{weather ? weather.name : 'Carregando…'}{weather?.fetched_at ? ` · atualizado às ${updatedAt(weather.fetched_at)}` : ''}</p>
        </div>
        <button type="button" className="icon-btn on-image" onClick={reload} aria-label="Atualizar"><Icon name="refresh" /></button>
      </header>

      {cities.length > 1 && (
        <div className="chips flush city-chips" role="tablist" aria-label="Cidade">
          {cities.map((c) => (
            <button key={c.id} role="tab" aria-selected={c.id === city} className={c.id === city ? 'on' : ''} onClick={() => setCity(c.id)}>
              <Icon name="pin" /> {c.name}
            </button>
          ))}
        </div>
      )}

      {(failed || weather?.ok === false) && !cur && (
        <section className="panel"><p className="muted"><Icon name="alert" /> Sem dados do clima agora{weather?.error ? ` (${weather.error})` : ''}. Tenta de novo em alguns minutos.</p></section>
      )}
      {weather?.stale && cur && (
        <p className="notice small"><Icon name="alert" /> Mostrando o dado das {updatedAt(weather.fetched_at)}: o serviço de clima não respondeu agora.</p>
      )}

      {cur && (
        <>
          <section className="panel weather-now">
            <WeatherIcon icon={cur.icon} day={cur.day} className="weather-big" />
            <div className="weather-temp">
              <strong>{fmtTemp(cur.temp)}</strong>
              <span>{cur.desc}</span>
              <small>Máx. {fmtTemp(cur.max)} · Mín. {fmtTemp(cur.min)}</small>
            </div>
            <dl className="weather-facts">
              <div><dt><Icon name="thermo" />Sensação</dt><dd>{fmtTemp(cur.feels)}</dd></div>
              <div><dt><Icon name="droplet" />Umidade</dt><dd>{cur.humidity ?? '—'}%</dd></div>
              <div><dt><Icon name="wind" />Vento</dt><dd>{cur.wind != null ? `${Math.round(cur.wind)} km/h ${windDir(cur.wind_dir)}` : '—'}</dd></div>
              <div><dt><Icon name="umbrella" />Chuva hoje</dt><dd>{cur.rain ?? '—'}%</dd></div>
              <div><dt><Icon name="sunrise" />Nascer</dt><dd>{fmtClock(cur.sunrise)}</dd></div>
              <div><dt><Icon name="sunset" />Pôr do sol</dt><dd>{fmtClock(cur.sunset)}</dd></div>
            </dl>
          </section>

          <section className="panel" aria-labelledby="h24">
            <h2 id="h24">Próximas 24 horas</h2>
            <ol className="hours" tabIndex={0} aria-label="Previsão por hora (role para o lado)">
              {data.hours.map((h, i) => (
                <li key={h.time}>
                  <span>{i === 0 ? 'Agora' : `${h.time.slice(11, 13)}h`}</span>
                  <WeatherIcon icon={h.icon} day={h.day} title={h.desc} />
                  <strong>{fmtTemp(h.temp)}</strong>
                  <small className={h.rain >= 50 ? 'rainy' : ''}>{h.rain != null ? `${h.rain}%` : ''}</small>
                </li>
              ))}
            </ol>
          </section>

          <section className="panel" aria-labelledby="d7">
            <h2 id="d7">7 dias</h2>
            <ul className="days">
              {data.days.map((d, i) => (
                <li key={d.date}>
                  <span className="day-name">{dayName(d.date, i)}</span>
                  <WeatherIcon icon={d.icon} title={d.desc} />
                  <span className="day-desc">{d.desc}</span>
                  <small className={d.rain >= 50 ? 'rainy' : ''}>{d.rain != null ? `${d.rain}%` : ''}</small>
                  <span className="day-range"><b>{fmtTemp(d.max)}</b> <span>{fmtTemp(d.min)}</span></span>
                </li>
              ))}
            </ul>
          </section>
          <p className="credit small">Dados: Open-Meteo.com</p>
        </>
      )}
    </div>
  )
}
