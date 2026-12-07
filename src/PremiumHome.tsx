import { useEffect, useState } from 'react';
import { ArrowUpRight, ArrowRight, Trophy, CalendarDays, UsersRound, ChartNoAxesColumn, LayoutGrid, Clapperboard, ChevronLeft, ChevronRight } from 'lucide-react';
import './club-premium.css';

type Destination='competiciones'|'partidos'|'plantilla'|'clasificaciones'|'alineacion'|'media';
type League={id:string;name:string;standings?:{team?:string;position?:string|number;points?:string|number;played?:string|number}[];updated_at?:string|null};
type Result={id:string;opponent:string;home_goals:number|null;away_goals:number|null;league:string|null;played_at:string;league_origin?:string|null};
const labels:Record<string,string>={vpg:'VPG Quinta C',afj:'AFJ Cuarta A',bronze:'VPG Bronze Zero',friendly:'Amistoso'};
const areas=[{id:'partidos',title:'Match centre',desc:'Resultados, análisis y estadísticas.',icon:CalendarDays},{id:'plantilla',title:'Primer equipo',desc:'Conoce a los jugadores del club.',icon:UsersRound},{id:'clasificaciones',title:'Clasificaciones',desc:'Consulta nuestra posición en cada liga.',icon:ChartNoAxesColumn},{id:'competiciones',title:'Competiciones',desc:'Todas nuestras ligas oficiales.',icon:Trophy},{id:'alineacion',title:'Tu once',desc:'Diseña y comparte tu alineación.',icon:LayoutGrid},{id:'media',title:'Media Hub',desc:'Vídeos, directos y estudio creativo.',icon:Clapperboard}] as const;
const featured=[{name:'MARC',number:'21',image:'/players/marc.png'},{name:'BRIAN',number:'10',image:'/players/brian.png'},{name:'ERIC',number:'12',image:'/players/eric.png'}];
function dateLabel(value:string){if(/^\d{4}-\d{2}-\d{2}$/.test(value))return value.split('-').reverse().join('/');const d=new Date(value);return Number.isNaN(d.getTime())?'Fecha no disponible':d.toLocaleDateString('es-ES',{timeZone:'Europe/Madrid',day:'numeric',month:'short'});}
export function PremiumHome({navigate,competitions,playerCount,rosterSaved}:{navigate:(page:Destination)=>void;competitions:League[];playerCount:number;rosterSaved:boolean}){
 const [active,setActive]=useState(0);
 const [results,setResults]=useState<Result[]>([]);
 const [dataMode,setDataMode]=useState('');
 const [busy,setBusy]=useState(true);
 useEffect(()=>{const ctrl=new AbortController();let alive=true;
  fetch('/api/matches/detailed',{signal:ctrl.signal}).then(async res=>{if(!res.ok)throw Error('Feed unavailable');const data=await res.json();if(!alive)return;setDataMode(res.headers.get('X-Club-Data')||'live');setResults((Array.isArray(data.matches)?data.matches:[]).filter((m:Result)=>m.home_goals!=null&&m.away_goals!=null).slice(0,8));}).catch(()=>{}).finally(()=>{if(alive)setBusy(false)});
  return()=>{alive=false;ctrl.abort()};
 },[]);
 const player=featured[active];
 return <main className="wrap premium-home">
  <div className="premium-kicker"><span><i/> TEMPORADA FC 27</span><span>CLUBES PRO · ESPAÑA</span></div>
  <section className="premium-hero">
   <div className="premium-field" aria-hidden="true"><div/><div/><div/></div>
   <div className="premium-copy">
    <div className="premium-label"><span/> WEB OFICIAL DEL CLUB</div>
    <h1>LOS<br/>INTOCABLES<span>.</span></h1>
    <p>Un escudo. Un equipo. Una forma de competir.</p>
    <div className="premium-actions"><button onClick={()=>navigate('partidos')}>Centro de partidos <ArrowRight size={18}/></button><button onClick={()=>navigate('plantilla')}>Primer equipo <ArrowUpRight size={17}/></button></div>
    <div className="premium-index"><strong>03</strong> competiciones <i/> <strong>{playerCount}</strong> jugadores {rosterSaved?'en copia guardada':'en plantilla'}</div>
   </div>
   <div className="premium-feature"><span className="premium-watermark" aria-hidden="true">{player.number}</span><div key={player.image} className="premium-portrait"><img src={player.image} alt={player.name} onError={e=>{e.currentTarget.hidden=true}}/></div><div className="premium-feature-info"><div><small>PRIMER EQUIPO · #{player.number}</small><strong>{player.name}</strong></div><div className="premium-arrows"><button aria-label="Jugador anterior" onClick={()=>setActive(n=>(n+featured.length-1)%featured.length)}><ChevronLeft size={20}/></button><button aria-label="Jugador siguiente" onClick={()=>setActive(n=>(n+1)%featured.length)}><ChevronRight size={20}/></button></div></div></div>
  </section>
  <section className="premium-block"><div className="premium-heading"><div><small>01 / MATCH CENTRE</small><h2>Últimos resultados</h2></div><button onClick={()=>navigate('partidos')}>Ver historial <ArrowRight size={16}/></button></div>
   {dataMode==='archive'||dataMode==='stale'?<p className="premium-data-note">Mostrando el historial guardado. Los resultados nuevos aparecerán cuando se actualice la conexión.</p>:null}
   <div className="premium-results">{results.length?results.slice(0,3).map(m=><button key={m.id} className="premium-result" onClick={()=>navigate('partidos')}><div className="premium-result-meta"><span>{labels[m.league||'']||'Sin clasificar'}</span><span>{dateLabel(m.played_at)}</span></div><div className="premium-score"><span>LOS INTOCABLES</span><strong>{m.home_goals} : {m.away_goals}</strong><span>{m.opponent}</span></div><div className="premium-result-foot"><span>FINALIZADO{['name','name_time','time_only'].includes(m.league_origin||'')?' · Liga estimada':''}</span><ArrowUpRight size={16}/></div></button>):<div className="premium-empty">{busy?'Cargando resultados…':'Todavía no hay resultados disponibles.'}</div>}</div>
  </section>
  <section className="premium-block"><div className="premium-heading"><div><small>02 / COMPETICIÓN</small><h2>En juego</h2></div><button onClick={()=>navigate('clasificaciones')}>Todas las tablas <ArrowRight size={16}/></button></div><div className="premium-leagues">{['vpg','afj','bronze'].map((id,i)=>{const c=competitions.find(x=>x.id===id);const own=c?.standings?.find(x=>/los\s*intocables/i.test(x.team||''));return <button key={id} onClick={()=>navigate('clasificaciones')}><div className="premium-league-top"><Trophy size={20}/><span>0{i+1}</span></div><h3>{labels[id]}</h3><div className="premium-league-stats"><div><strong>{own?.position??'—'}</strong><small>POSICIÓN</small></div><div><strong>{own?.points??'—'}</strong><small>PUNTOS</small></div><div><strong>{own?.played??'—'}</strong><small>PARTIDOS</small></div></div><div className="premium-result-foot"><span>{c?.updated_at?'Datos '+dateLabel(c.updated_at):'Datos pendientes'}</span><ArrowUpRight size={16}/></div></button>})}</div></section>
  <section className="premium-block"><div className="premium-heading"><div><small>03 / EL CLUB</small><h2>Todo en un lugar</h2></div></div><div className="premium-areas">{areas.map(({id,title,desc,icon:Icon})=><button key={id} onClick={()=>navigate(id)}><Icon size={23}/><div><h3>{title}</h3><p>{desc}</p></div><ArrowUpRight size={20}/></button>)}</div></section>
 </main>
}
