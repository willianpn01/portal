// Ícones SVG próprios (traço 1,7 px). Os primeiros vêm do mock da interface (mock-portal/portal.js).
const PATHS = {
  brand: <><path d="M12 22V8m0 6C6 14 3 11 3 5c5 0 9 3 9 9Zm0 3c0-6 3-9 9-10 0 6-3 10-9 10Z" /><path d="m12 8 3-5M12 8 9 3" /></>,
  home: <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z" />,
  folder: <path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />,
  download: <path d="M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4" />,
  upload: <path d="M12 16V4m-4 4 4-4 4 4M4 16v4h16v-4" />,
  game: <path d="M7 7h10c2 0 3 1 4 4l1 5c.4 2-1.4 4-3.5 2.3L16 16H8l-2.5 2.3C3.4 20 1.6 18 2 16l1-5c1-3 2-4 4-4Zm0 3v4m-2-2h4m6-1h.01m3 2h.01" />,
  more: <path d="M4 6h16M4 12h16M4 18h16" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" /></>,
  moon: <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z" />,
  'cloud-sun': <><path d="M7 19a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" /><path d="M5 8a3 3 0 0 1 4-3M2 7l1 .1M7 2v1m4 0 .7-1" /></>,
  'cloud-moon': <><path d="M7 19a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" /><path d="M9.5 3.5A4 4 0 0 0 4 8" /></>,
  cloud: <path d="M7 19a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" />,
  fog: <><path d="M7 14a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7" /><path d="M4 17h16M6 20h12" /></>,
  drizzle: <><path d="M7 15a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" /><path d="M9 18v1m4-1v1m4-1v1" /></>,
  rain: <><path d="M7 14a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" /><path d="m9 17-1 3m5-3-1 3m5-3-1 3" /></>,
  snow: <><path d="M7 14a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" /><path d="M8 18h.01M12 18h.01M16 18h.01M10 21h.01M14 21h.01" strokeWidth="2.4" /></>,
  storm: <><path d="M7 14a4 4 0 1 1 1-8 5 5 0 0 1 9 1 3.5 3.5 0 0 1 0 7Z" /><path d="m13 14-3 4h4l-3 4" /></>,
  news: <path d="M4 20h15a2 2 0 0 0 2-2V5H7v13a2 2 0 0 1-4 0v-9h4m4 0h6m-6 4h6m-6 4h4" />,
  radio: <><rect x="3" y="8" width="18" height="12" rx="2" /><path d="m5 8 13-5m-7 10h6m-6 3h6" /><circle cx="7" cy="14" r="1.5" /></>,
  server: <><rect x="3" y="4" width="18" height="7" rx="2" /><rect x="3" y="13" width="18" height="7" rx="2" /><path d="M7 7.5h.01M7 16.5h.01m3-9h7m-7 9h7" /></>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6" />,
  back: <path d="M20 12H5m6-6-6 6 6 6" />,
  pin: <><path d="M19 9c0 5-7 11-7 11S5 14 5 9a7 7 0 1 1 14 0Z" /><circle cx="12" cy="9" r="2" /></>,
  'chevron-down': <path d="m6 9 6 6 6-6" />,
  'chevron-up': <path d="m6 15 6-6 6 6" />,
  right: <path d="m9 6 6 6-6 6" />,
  play: <path d="m9 5 11 7-11 7Z" fill="currentColor" stroke="none" />,
  pause: <path d="M9 5v14m6-14v14" strokeWidth="3" />,
  plus: <path d="M12 5v14M5 12h14" />,
  check: <path d="m5 12 4 4L19 6" />,
  trash: <path d="M4 7h16m-14 0 1 14h10l1-14M9 7V4h6v3m-5 4v6m4-6v6" />,
  film: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M7 5v14M17 5v14M3 10h4m-4 4h4m10-4h4m-4 4h4" /></>,
  music: <><path d="M9 18V5l11-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="17" cy="16" r="3" /></>,
  image: <><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="2" /><path d="m21 16-5-5-9 9" /></>,
  file: <><path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8Z" /><path d="M14 3v5h5" /></>,
  text: <><path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8Z" /><path d="M14 3v5h5M9 13h6m-6 4h6" /></>,
  archive: <><rect x="3" y="4" width="18" height="5" rx="1" /><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9m-9 4h4" /></>,
  ban: <><circle cx="12" cy="12" r="9" /><path d="m6 6 12 12" /></>,
  link: <path d="m10 14 4-4m-6 7-1 1a4 4 0 0 1-5-5l4-4a4 4 0 0 1 6 0m4-2 1-1a4 4 0 0 1 5 5l-4 4a4 4 0 0 1-6 0" />,
  x: <path d="m6 6 12 12M18 6 6 18" />,
  dots: <path d="M5 12h.01M12 12h.01M19 12h.01" strokeWidth="3" />,
  select: <><rect x="4" y="4" width="16" height="16" rx="3" /><path d="m8 12 3 3 5-6" /></>,
  refresh: <path d="M20 11a8 8 0 0 0-14.5-4.5L4 8m0-5v5h5M4 13a8 8 0 0 0 14.5 4.5L20 16m0 5v-5h-5" />,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
  star: <path d="m12 3 2.8 5.8 6.2.9-4.5 4.4 1 6.3L12 17.5 6.5 20.4l1-6.3L3 9.7l6.2-.9Z" />,
  'star-on': <path d="m12 3 2.8 5.8 6.2.9-4.5 4.4 1 6.3L12 17.5 6.5 20.4l1-6.3L3 9.7l6.2-.9Z" fill="currentColor" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  sliders: <path d="M4 6h10m4 0h2M4 12h4m4 0h8M4 18h12m4 0h0M14 4v4M8 10v4m8 2v4" />,
  eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></>,
  'eye-off': <><path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6A17 17 0 0 0 2 12s3.5 7 10 7a9.700 9.700 0 0 0 5.4-1.6" /><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" /></>,
  volume: <><path d="M11 5 6 9H3v6h3l5 4Z" /><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" /></>,
  external: <path d="M14 4h6v6m0-6-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />,
  wind: <path d="M3 8h11a3 3 0 1 0-3-3M3 12h16a3 3 0 1 1-3 3M3 16h8" />,
  droplet: <path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11Z" />,
  thermo: <path d="M14 14.8V5a2 2 0 1 0-4 0v9.8a4 4 0 1 0 4 0Z" />,
  sunrise: <path d="M12 3v5m-4-2 4-3 4 3M4 18a8 8 0 0 1 16 0M2 21h20M4.9 11.5l1.4 1.4m12.8-1.4-1.4 1.4" />,
  sunset: <path d="M12 8V3m-4 2 4 3 4-3M4 18a8 8 0 0 1 16 0M2 21h20M4.9 11.5l1.4 1.4m12.8-1.4-1.4 1.4" />,
  umbrella: <path d="M3 12a9 9 0 0 1 18 0Zm9 0v7a2 2 0 0 1-4 0" />,
  edit: <path d="m4 20 4-1 11-11-3-3L5 16Zm10-13 3 3" />,
  copy: <><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3" /></>,
  move: <path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Zm9 3 3 3-3 3m-4-3h7" />,
  palette: <><path d="M12 3a9 9 0 1 0 0 18c1 0 1.5-.8 1.5-1.5 0-1-.8-1.5-.8-2.3 0-.8.7-1.5 1.5-1.5H17a4 4 0 0 0 4-4c0-4.7-4-8.7-9-8.7Z" /><circle cx="7.5" cy="11" r="1" /><circle cx="10" cy="7" r="1" /><circle cx="15" cy="7.5" r="1" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
  alert: <><path d="M12 3 2 20h20Z" /><path d="M12 10v4m0 3h.01" /></>,
  heart: <path d="M12 20s-8-4.5-8-10a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 10c0 5.5-8 10-8 10Z" />,
  'heart-on': <path d="M12 20s-8-4.5-8-10a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 10c0 5.5-8 10-8 10Z" fill="currentColor" />,
  share: <><circle cx="18" cy="5" r="2.5" /><circle cx="6" cy="12" r="2.5" /><circle cx="18" cy="19" r="2.5" /><path d="m8.2 10.8 7.6-4.6m-7.6 7 7.6 4.6" /></>,
}

export default function Icon({ name, className = '', size, title, ...rest }) {
  const style = size ? { width: size, height: size } : undefined
  return (
    <svg className={`icon ${className}`} style={style} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden={title ? undefined : true}
      role={title ? 'img' : undefined} {...rest}>
      {title && <title>{title}</title>}
      {PATHS[name] || PATHS.file}
    </svg>
  )
}

// Ícone do clima pelo nome vindo da API, com variação noturna.
export function WeatherIcon({ icon, day = true, ...rest }) {
  let name = icon || 'cloud'
  if (!day && name === 'sun') name = 'moon'
  if (!day && name === 'cloud-sun') name = 'cloud-moon'
  return <Icon name={name} {...rest} />
}
