import { useEffect, useRef, useState } from 'react';
import { Headphones, Pause, Play, Volume2, VolumeX, X, ChevronUp } from 'lucide-react';
import './clubRadio.css';

const VOLUME_KEY = 'li-radio-volume';
const COLLAPSED_KEY = 'li-radio-collapsed';
function getPreference(key: string) {
  try { return localStorage.getItem(key); } catch { return null; }
}
function setPreference(key: string, value: string) {
  try { localStorage.setItem(key, value); } catch { /* privacy mode */ }
}
function initialVolume() {
  const saved = getPreference(VOLUME_KEY);
  const number = saved === null ? 0.25 : Number(saved);
  return Number.isFinite(number) ? Math.min(1, Math.max(0, number)) : 0.25;
}
type RadioConfig = { name: string; url: string };
export function ClubRadio() {
  const [config, setConfig] = useState<RadioConfig | null>(null);
  const [volume, setVolume] = useState(initialVolume);
  const [collapsed, setCollapsed] = useState(() => getPreference(COLLAPSED_KEY) !== '0');
  const [state, setState] = useState<'stopped' | 'loading' | 'playing' | 'error'>('stopped');
  const audio = useRef<HTMLAudioElement>(null);
  const generation = useRef(0);
  const active = useRef(false);
  const lastVolume = useRef(volume || 0.25);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/radio/config', { signal: controller.signal, cache: 'no-store' })
      .then(r => r.ok ? r.json() : null)
      .then(data => {
        if (typeof data?.name === 'string' && typeof data?.url === 'string' && data.url) {
          const url = new URL(data.url, location.origin);
          if (url.protocol === 'https:' || url.origin === location.origin) setConfig({name: data.name, url: url.href});
        }
      }).catch(() => {});
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (audio.current) audio.current.volume = volume;
    if (volume > 0) lastVolume.current = volume;
    setPreference(VOLUME_KEY, String(volume));
  }, [volume, config]);
  function stop(next: 'stopped' | 'error' = 'stopped') {
    generation.current++;
    active.current = false;
    const element = audio.current;
    if (element) {
      element.pause();
      element.removeAttribute('src');
      element.load();
    }
    setState(next);
  }
  async function start() {
    const element = audio.current;
    if (!element || !config || active.current) return;
    const request = ++generation.current;
    active.current = true;
    setState('loading');
    element.volume = volume;
    element.src = config.url;
    try {
      await element.play();
      if (request === generation.current) setState('playing');
    } catch {
      if (request === generation.current) stop('error');
    }
  }
  function toggleCollapsed() {
    const next = !collapsed;
    setCollapsed(next);
    setPreference(COLLAPSED_KEY, next ? '1' : '0');
  }
  
  const running = state === 'playing' || state === 'loading';
  return <section className={'li-radio'+(collapsed?' li-radio--small':'')} aria-label="Radio de fondo">
    <audio ref={audio} preload="none" onPlaying={() => active.current && setState('playing')} onWaiting={() => active.current && setState('loading')} onError={() => active.current && stop('error')} onEnded={() => stop()} />
    <div className="li-radio-top">
      <button type="button" className="li-radio-play" aria-label={running?'Detener radio':'Escuchar radio'} title={running?'Detener radio':'Escuchar radio'} onClick={() => running ? stop() : config ? void start() : window.open('https://www.flaixfm.cat/', '_blank', 'noopener,noreferrer')}>
        {running ? <Pause size={18} fill="currentColor"/> : <Play size={18} fill="currentColor"/>}
      </button>
      <div className="li-radio-title">
        <strong><Headphones size={14} aria-hidden="true"/> {config?.name || 'Flaix FM'}</strong>
        <span role="status">{!config?'Emisión no disponible':state==='playing'?'En directo':state==='loading'?'Conectando…':state==='error'?'No disponible · reintentar':'Radio apagada'}</span>
      </div>
      <button type="button" className="li-radio-icon" aria-label={collapsed?'Mostrar controles':'Ocultar y detener radio'} aria-expanded={!collapsed} onClick={() => { if (!collapsed) stop(); toggleCollapsed(); }}>{collapsed?<ChevronUp size={18}/>:<X size={18}/>}</button>
    </div>
    {!collapsed&&<div className="li-radio-volume">
      <button type="button" className="li-radio-icon" title={volume?'Silenciar':'Activar sonido'} aria-label={volume?'Silenciar radio':'Activar sonido'} onClick={() => setVolume(volume?0:lastVolume.current)}>{volume?<Volume2 size={18}/>:<VolumeX size={18}/>}</button>
      <input type="range" min="0" max="1" step="0.01" value={volume} aria-label="Volumen de la radio" onChange={event => setVolume(Number(event.currentTarget.value))}/>
      <span>{Math.round(volume*100)}%</span>
    </div>}
  </section>;
}
