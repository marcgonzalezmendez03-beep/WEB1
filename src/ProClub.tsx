import {useEffect,useMemo,useState,type ReactNode} from 'react';
import {Activity,ArrowDownRight,ArrowLeft,ArrowRight,ArrowUpRight,CalendarDays,ChartNoAxesColumn,ChevronRight,CirclePlay,Clapperboard,Clock3,ExternalLink,House,LayoutGrid,Search,LogIn,LogOut,Menu,Newspaper,Radio,Settings,ShieldCheck,Target,Trophy,Users,Video,X,Zap} from 'lucide-react';
import {portraitUrl} from './playerPortraits';
import seedNews from '../data/monid_news_seed.json';
import archive from '../data/match_history.json';

export type ClubPage='inicio'|'competiciones'|'partidos'|'plantilla'|'clasificaciones'|'alineacion'|'relampagos'|'media'|'overlays'|'season'|'broadcast'|'videos'|'noticias';
export type HubMatch={id:string;opponent:string;played_at:string;home_goals:number;away_goals:number;league?:string|null;source:string;outcome:'W'|'D'|'L'};
type Monitor={url?:string;status?:string;updated_at?:string|null;last_change?:string|null};
export type CompCard={id:string;name:string;position?:string|null;points?:string|null;teams:number;verified_at?:string|null;snapshot_status?:string;monitor?:Monitor};
type NewsItem={id:string;url:string;author:string;text:string;posted_at:string;source:string};
type NewsSource={status:string;updated_at?:string|null;items:NewsItem[];url?:string};
type MediaItem={title:string;url:string;thumbnail?:string;posted_at?:string};
type Hub={checked_at:string;matches:HubMatch[];competitions:CompCard[];tournaments:{id:string;name:string;date:string;start:string;teams:number;played:number;total:number;verified:number;status:string}[];news:{sources:Record<string,NewsSource>;configured:boolean;coverage:string};media:Record<string,{status:string;items:MediaItem[];updated_at?:string}>;monid_cost_limit:number};
type Account={logged_in:boolean;username:string|null;is_admin:boolean};
type NavItem={id:ClubPage;name:string;icon:typeof House};
const groups:{name:string;items:NavItem[]}[]=[
 {name:'Principal',items:[{id:'inicio',name:'Inicio',icon:House},{id:'noticias',name:'Noticias',icon:Newspaper}]},
 {name:'Competición',items:[{id:'partidos',name:'Partidos',icon:CalendarDays},{id:'competiciones',name:'Competiciones',icon:Trophy},{id:'clasificaciones',name:'Clasificaciones',icon:ChartNoAxesColumn},{id:'relampagos',name:'Relámpagos',icon:Zap}]},
 {name:'Primer equipo',items:[{id:'plantilla',name:'Plantilla',icon:Users},{id:'alineacion',name:'Alineación',icon:Target}]},
 {name:'Estudio',items:[{id:'media',name:'Media Hub',icon:Clapperboard},{id:'overlays',name:'Stream Overlays',icon:Radio}]},
];
const navAll=groups.flatMap(g=>g.items);
export const pageNames:Record<ClubPage,string>={inicio:'Inicio',noticias:'Noticias',partidos:'Partidos',competiciones:'Competiciones',clasificaciones:'Clasificaciones',relampagos:'Relámpagos',plantilla:'Plantilla',alineacion:'Alineación',media:'Media Hub',overlays:'Stream Overlays',season:'Season Reveal',broadcast:'Broadcast Studio',videos:'Vídeos y clips'};
const leagueNames:Record<string,string>={afj:'AFJ',vpg:'VPG',bronze:'Bronze Zero',friendly:'Amistoso'};
const outcomeNames={W:'Victoria',D:'Empate',L:'Derrota'};
const fallbackMatches:HubMatch[]=archive.filter(r=>typeof r.home_goals==='number'&&typeof r.away_goals==='number').map(r=>({id:r.id,opponent:r.opponent,played_at:r.played_at,home_goals:r.home_goals,away_goals:r.away_goals,league:r.league,source:'Historial',outcome:(r.home_goals>r.away_goals?'W':r.home_goals===r.away_goals?'D':'L') as HubMatch['outcome']})).sort((a,b)=>b.played_at.localeCompare(a.played_at)).slice(0,5);
const fallbackSources:Record<string,NewsSource>=Object.fromEntries(Object.entries(seedNews.sources).map(([handle,s])=>[handle,{...s,updated_at:seedNews.checked_at,url:'https://x.com/'+handle}]));
export function useClubHub(){
 const [hub,setHub]=useState<Hub|null>(null),[status,setStatus]=useState<'loading'|'ok'|'error'>('loading');
 const [generation,setGeneration]=useState(0);
 useEffect(()=>{let active=true,running=false;const controller=new AbortController();async function load(){if(running)return;running=true;try{const r=await fetch('/api/club-hub',{cache:'no-store',signal:controller.signal});if(!r.ok)throw Error();const d=await r.json();if(!Array.isArray(d.matches)||!Array.isArray(d.competitions)||!Array.isArray(d.tournaments)||!d.news?.sources)throw Error();if(active){setHub(d);setStatus('ok')}}catch{if(active)setStatus('error')}finally{running=false}}void load();const timer=setInterval(()=>void load(),60000);return()=>{active=false;controller.abort();clearInterval(timer)}},[generation]);
 return {hub,status,refresh:()=>setGeneration(n=>n+1)};
}
function displayDate(value?:string|null,full=false){if(!value)return 'Sin fecha';const d=new Date(/^\d{4}-\d{2}-\d{2}$/.test(value)?value+'T12:00:00':value);return Number.isNaN(d.getTime())?'Sin fecha':d.toLocaleDateString('es-ES',{day:'numeric',month:full?'long':'short',...(full?{year:'numeric'}:{}),timeZone:'Europe/Madrid'})}
function safeExternal(url?:string){try{if(!url)return '';const u=new URL(url);return u.protocol==='https:'&&!u.username&&!u.password?u.href:''}catch{return ''}}
function navHref(id:ClubPage){return id==='inicio'?'/':'/?page='+encodeURIComponent(id)}
function ClubMark({small=false}:{small?:boolean}){return <span className={'pro-mark'+(small?' pro-mark-small':'')} aria-hidden="true">LI</span>}
function navClick(e:React.MouseEvent<HTMLAnchorElement>,id:ClubPage,go:(id:ClubPage)=>void){if(!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey&&e.button===0){e.preventDefault();go(id)}}
export function ProShell({page,account,go,children,status,hub}:{page:ClubPage;account:Account;go:(p:ClubPage)=>void;children:ReactNode;status:string;hub:Hub|null}){
 const [open,setOpen]=useState(false);
 const [search,setSearch]=useState('');
 const navigate=(id:ClubPage)=>{go(id);setOpen(false);setSearch('')};
 useEffect(()=>{if(!open)return;const close=(e:KeyboardEvent)=>{if(e.key==='Escape')setOpen(false)};window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close)},[open]);
 const activeName=pageNames[page];
 const navGroups=groups.map(g=>({...g,items:g.items.filter(x=>x.name.toLocaleLowerCase('es').includes(search.trim().toLocaleLowerCase('es')))})).filter(g=>g.items.length);
 const newsCount=Object.values(hub?.news.sources||fallbackSources).reduce((n,s)=>n+s.items.length,0);
 return <div className="pro-layout">
  {open&&<button className="pro-scrim" onClick={()=>setOpen(false)} aria-label="Cerrar menú"/>}
  <aside className={'pro-sidebar '+(open?'pro-sidebar-open':'')} aria-label="Navegación del club" id="pro-navigation">
   <a className="pro-brand" href="/" onClick={e=>navClick(e,'inicio',navigate)}><ClubMark/><span><strong>LOS INTOCABLES</strong><small>FÚTBOL CLUB · FC 27</small></span></a><button className="pro-drawer-close" aria-label="Cerrar navegación" onClick={()=>setOpen(false)}><X size={20}/></button>
   <div className="pro-side-main"><label className="pro-nav-search"><Search size={16}/><input aria-label="Buscar sección" placeholder="Buscar sección…" value={search} onChange={e=>setSearch(e.target.value)}/></label>
    <nav aria-label="Menú principal">{navGroups.map(g=><div key={g.name} className="pro-nav-group"><span>{g.name}</span>{g.items.map(n=><a href={navHref(n.id)} onClick={e=>navClick(e,n.id,navigate)} key={n.id} aria-current={page===n.id?'page':undefined} className={page===n.id?'pro-current':''}><n.icon size={18}/><span>{n.name}</span>{n.id==='noticias'&&newsCount>0?<b>{newsCount}</b>:page===n.id?<ChevronRight size={14}/>:null}</a>)}</div>)}{!navGroups.length&&<p>No hay secciones.</p>}</nav>
   </div>
   <div className="pro-side-bottom"><a href="https://www.twitch.tv/losintocablesfc" target="_blank" rel="noreferrer"><Radio size={17}/> Canal de Twitch <ArrowUpRight size={14}/></a>{account.is_admin&&<a href="/admin"><Settings size={17}/> Panel de control <ChevronRight size={14}/></a>}<div className="pro-side-data"><span className={'pro-dot '+(status==='ok'?'pro-online':'')}/><div><strong>{status==='ok'?'Datos del club':'Centro del club'}</strong><small>{status==='ok'?'Consulta disponible':status==='loading'?'Consultando fuentes…':'Historial disponible'}</small></div></div></div>
  </aside>
  <div className="pro-workspace">
   <header className="pro-topbar"><div className="pro-topbar-main"><button className="pro-menu-toggle" onClick={()=>setOpen(v=>!v)} aria-label={open?'Cerrar menú':'Abrir menú'} aria-expanded={open} aria-controls="pro-navigation">{open?<X size={23}/>:<Menu size={23}/>}</button><a href="/" className="pro-mobile-brand" onClick={e=>navClick(e,'inicio',navigate)}><ClubMark small/><span>LOS INTOCABLES</span></a><div className="pro-breadcrumb"><span>Los Intocables FC</span><ChevronRight size={14}/><strong>{activeName}</strong></div></div><div className="pro-top-actions"><a className="pro-news-shortcut" href={navHref('noticias')} onClick={e=>navClick(e,'noticias',navigate)} aria-label="Noticias"><Newspaper size={19}/></a>{account.logged_in?<><span className="pro-user">{account.username}</span><a className="pro-auth" href={account.is_admin?'/admin':'/perfil'}><Settings size={16}/><span>{account.is_admin?'Panel':'Mi perfil'}</span></a><a href="/logout" className="pro-news-shortcut" aria-label="Cerrar sesión"><LogOut size={18}/></a></>:<a className="pro-auth" href="/login"><LogIn size={17}/><span>Iniciar sesión</span></a>}</div></header>
   {children}
   <footer className="pro-footer"><div><ClubMark small/><span><strong>LOS INTOCABLES FC</strong><small>Clubes Pro · FC 27</small></span></div><nav aria-label="Enlaces del pie">{navAll.filter(x=>['partidos','relampagos','noticias'].includes(x.id)).map(x=><a key={x.id} href={navHref(x.id)} onClick={e=>navClick(e,x.id,navigate)}>{x.name}</a>)}<a href="https://x.com/LosIntocablesFC" target="_blank" rel="noreferrer">X <ExternalLink size={12}/></a></nav></footer>
  </div>
 </div>
}

function MatchOutcome({m}:{m:HubMatch}){return <span className={'pro-result-chip pro-result-'+m.outcome} title={outcomeNames[m.outcome]}>{m.outcome==='W'?'V':m.outcome==='D'?'E':'D'}</span>}
function RecentResults({matches,go}:{matches:HubMatch[];go:(p:ClubPage)=>void}){
 const latest=matches[0];
 return <article className="pro-panel pro-latest"><div className="pro-panel-head"><div><span className="pro-overline">Competición</span><h2>Último resultado</h2></div><button className="pro-icon-button" onClick={()=>go('partidos')} aria-label="Ver partidos"><ArrowUpRight size={19}/></button></div>
 {latest?<><div className="pro-match-info"><span>{leagueNames[latest.league||'']||'Sin clasificar'}</span><span>{displayDate(latest.played_at,true)}</span></div><div className="pro-scoreboard"><div><ClubMark/><strong>Los Intocables</strong></div><div className="pro-score">{latest.home_goals}<span>:</span>{latest.away_goals}</div><div><span className="pro-rival-mark">{latest.opponent.split(/\s+/).slice(0,2).map(s=>s[0]).join('')}</span><strong>{latest.opponent}</strong></div></div><div className="pro-score-footer"><span className={'pro-outcome pro-result-'+latest.outcome}>{outcomeNames[latest.outcome]}</span><span>{latest.source}</span></div><div className="pro-form"><span>Últimos {matches.length} partidos</span><div>{matches.slice().reverse().map(m=><MatchOutcome key={m.id} m={m}/>)}</div></div></>:<p className="pro-empty">Aún no hay resultados confirmados.</p>}
 </article>
}
function TournamentWidget({hub,go}:{hub:Hub|null;go:(p:ClubPage)=>void}){
 const t=hub?.tournaments?.find(x=>x.status!=='finished')||hub?.tournaments?.[0];
 const percent=t?.total?Math.round(t.played/t.total*100):0;
 return <article className="pro-panel pro-tournament"><div className="pro-panel-head"><div><span className="pro-overline">Clubes Pro</span><h2>Relámpagos</h2></div><span className="pro-small-zap"><Zap size={22} fill="currentColor"/></span></div>{t?<><h3>{t.name}</h3><div className="pro-event-meta"><span><CalendarDays size={15}/>{displayDate(t.date)}</span><span><Clock3 size={15}/>{t.start} h</span><span><Users size={15}/>{t.teams} equipos</span></div><div className="pro-event-progress"><span>{t.played}/{t.total} actas</span><strong>{percent}%</strong></div><div className="pro-progress"><span style={{width:percent+'%'}}/></div></>:<><h3>Torneos del club</h3><p className="pro-empty">{hub?'No hay torneos publicados actualmente.':'Consulta el calendario de torneos y sus resultados.'}</p></>}
 <button className="pro-button pro-button-secondary" onClick={()=>go('relampagos')}>Centro de competición <ArrowRight size={17}/></button></article>
}
export function CompetitionCards({cards,go,full=false}:{cards:CompCard[];go:(p:ClubPage)=>void;full?:boolean}){
 const defaultCards:CompCard[]=[{id:'afj',name:'AFJ · 4ª División',teams:0},{id:'vpg',name:'VPG · 5ª División C',teams:0},{id:'bronze',name:'VPG · Bronze Zero',teams:0}];
 const data=cards.length?cards:defaultCards;
 return <div className={'pro-comp-grid '+(full?'pro-comp-full':'')}>{data.map((c,i)=><article className="pro-panel pro-comp-card" key={c.id}><div className="pro-comp-top"><span className={'pro-league-logo pro-league-'+i}>{c.id==='afj'?'AFJ':c.id==='vpg'?'VPG':'BZ'}</span><span className={'pro-source-tag '+(c.verified_at?'pro-source-ok':'')}>{c.verified_at?'Datos publicados':'Pendiente'}</span></div><h3>{c.name}</h3><div className="pro-comp-stats"><div><span>Posición</span><b>{c.position||'—'}</b></div><div><span>Puntos</span><b>{c.points||'—'}</b></div><div><span>Equipos</span><b>{c.teams||'—'}</b></div></div><div className="pro-comp-meta"><span>Clasificación · {displayDate(c.verified_at)}</span>{full&&c.monitor?.status&&<span className={c.monitor.status==='ok'?'pro-green':''}>{c.monitor.status==='ok'?'Fuente consultada por Monid':c.monitor.status==='error'?'Fuente no confirmada':'Monitor pendiente'}</span>}</div><div className="pro-comp-actions"><button onClick={()=>go('clasificaciones')}>Ver clasificación <ChevronRight size={15}/></button>{full&&safeExternal(c.monitor?.url)&&<a href={safeExternal(c.monitor?.url)} target="_blank" rel="noreferrer">Fuente oficial <ExternalLink size={13}/></a>}</div></article>)}</div>
}
export function NewsFeed({hub,compact=false}:{hub:Hub|null;compact?:boolean}){
 const sources=hub?.news.sources||fallbackSources;
 const posts=Object.values(sources).flatMap(s=>s.items.map(p=>({...p,sourceState:s.status}))).sort((a,b)=>b.posted_at.localeCompare(a.posted_at)).slice(0,compact?3:12);
 return <div className="pro-news-feed">{posts.length?posts.map(p=><a className="pro-news-item" key={p.id} href={safeExternal(p.url)||'https://x.com/'+p.author} target="_blank" rel="noopener noreferrer"><span className={'pro-news-avatar '+(p.author==='AFJSpain'?'pro-afj':'')}>{p.author==='AFJSpain'?'AFJ':'LI'}</span><div><div className="pro-news-meta"><strong>{p.author==='AFJSpain'?'AFJ España':'Los Intocables FC'}</strong><span>{displayDate(p.posted_at)} {p.sourceState==='cached'?'· Consulta guardada':''}</span></div><p>{p.text}</p><small>Ver publicación en X <ArrowUpRight size={12}/></small></div></a>):<p className="pro-empty">No se han localizado publicaciones indexadas. Puedes consultar los perfiles oficiales.</p>}<div className="pro-social-links">{Object.entries(sources).map(([account,s])=><a key={account} href={safeExternal(s.url)||'https://x.com/'+account} target="_blank" rel="noreferrer">@{account} <ExternalLink size={12}/></a>)}</div></div>
}
export function NewsPage({hub,status}:{hub:Hub|null;status:string}){
 const media=Object.entries(hub?.media||{}).flatMap(([platform,s])=>s.items.map(i=>({...i,platform}))).filter(m=>safeExternal(m.url));
 return <div className="pro-news-page"><article className="pro-panel"><div className="pro-panel-head"><div><span className="pro-overline">Noticias del club</span><h2>Publicaciones oficiales</h2></div><span className="pro-source-tag"><ShieldCheck size={14}/> Monid · 0 USD</span></div><p className="pro-muted">Publicaciones públicas localizadas por búsqueda en X. La cobertura puede ser incompleta.{status==='error'?' Última consulta conservada.':''}</p><NewsFeed hub={hub}/></article><article className="pro-panel"><div className="pro-panel-head"><div><span className="pro-overline">Contenido oficial</span><h2>Vídeos y directos</h2></div><CirclePlay size={23}/></div>{media.length?<div className="pro-video-grid">{media.map((m,i)=><a key={m.url+i} href={safeExternal(m.url)} target="_blank" rel="noreferrer">{safeExternal(m.thumbnail)?<img src={safeExternal(m.thumbnail)} alt="" loading="lazy" referrerPolicy="no-referrer"/>:<div className="pro-video-placeholder"><Video size={28}/></div>}<strong>{m.title}</strong><small>{m.platform} · {displayDate(m.posted_at)}</small></a>)}</div>:<p className="pro-empty">Las publicaciones de YouTube y TikTok aparecerán al conectar las cuentas oficiales.</p>}<a className="pro-button pro-button-secondary" href="https://www.twitch.tv/losintocablesfc" target="_blank" rel="noreferrer">Canal oficial de Twitch <ExternalLink size={16}/></a></article></div>
}
export function ClubHome({players,hub,status,go,refresh,fallbackCards}:{players:string[][];hub:Hub|null;status:string;go:(p:ClubPage)=>void;refresh:()=>void;fallbackCards:CompCard[]}){
 const matches=hub?.matches?.length?hub.matches:fallbackMatches;
 const portraits=useMemo(()=>{const preferred=['21','10','12','1'];const sorted=players.slice().sort((a,b)=>{const index=(x:string)=>preferred.includes(x)?preferred.indexOf(x):preferred.length;return index(a[2])-index(b[2])});return sorted.filter(p=>portraitUrl(p)).slice(0,3)},[players]);
 const shortcuts=[{id:'plantilla',title:'Plantilla',description:'Dorsales, posiciones y jugadores',icon:Users},{id:'alineacion',title:'Alineación',description:'Diseña y comparte tu once',icon:LayoutGrid},{id:'media',title:'Media Hub',description:'Clips, gráficos y retransmisiones',icon:Clapperboard}] as const;
 return <div className="pro-dashboard">
  <section className="pro-hero"><div className="pro-hero-copy"><div className="pro-hero-kicker"><span className="pro-dot pro-online"/> CLUBES PRO · EA SPORTS FC 27</div><h1>LOS<br/>INTOCABLES <span>FC.</span></h1><p>El centro oficial del club. Resultados, plantilla, torneos y la actividad de nuestra comunidad.</p><div className="pro-hero-buttons"><button className="pro-button pro-button-primary" onClick={()=>go('partidos')}>Ver partidos <ArrowRight size={19}/></button><button className="pro-button pro-button-ghost" onClick={()=>go('plantilla')}>Primer equipo <Users size={18}/></button></div></div><div className="pro-hero-visual" aria-hidden="true"><div className="pro-field-lines"/><div className="pro-ghost-letters">LI</div><div className="pro-portraits">{portraits.map((p,i)=><div className={'pro-portrait pro-portrait-'+i} key={p[2]+p[0]}><img src={portraitUrl(p)} alt="" onError={e=>{e.currentTarget.parentElement!.hidden=true}}/><span><b>{p[0]}</b><small>#{p[2]} · {p[1]}</small></span></div>)}</div><span className="pro-hero-team-label">LOS INTOCABLES · PRIMER EQUIPO</span></div></section>
  <div className="pro-dashboard-heading"><div><h2>Centro del club</h2><p>{status==='ok'?'Últimas actas y datos de competición disponibles.':status==='loading'?'Consultando datos del club…':'Se muestran los últimos datos disponibles.'}</p></div><button className="pro-button pro-button-secondary" onClick={refresh}><Activity size={17}/> Actualizar</button></div>
  <div className="pro-feature-grid"><RecentResults matches={matches} go={go}/><TournamentWidget hub={hub} go={go}/></div>
  <div className="pro-dashboard-heading"><div><h2>Competiciones</h2></div><button className="pro-link-button" onClick={()=>go('competiciones')}>Ver todas <ChevronRight size={16}/></button></div><CompetitionCards cards={hub?.competitions||fallbackCards} go={go}/>
  <div className="pro-home-bottom"><article className="pro-panel"><div className="pro-panel-head"><div><span className="pro-overline">Actualidad</span><h2>El club en X</h2></div><button className="pro-icon-button" onClick={()=>go('noticias')} aria-label="Ver todas las noticias"><ArrowUpRight size={19}/></button></div><NewsFeed hub={hub} compact/></article><article className="pro-panel"><div className="pro-panel-head"><div><span className="pro-overline">Equipo y creación</span><h2>Acceso rápido</h2></div></div><div className="pro-shortcuts">{shortcuts.map(x=><button key={x.id} onClick={()=>go(x.id)}><span className="pro-shortcut-icon"><x.icon size={23}/></span><span><strong>{x.title}</strong><small>{x.description}</small></span><ChevronRight size={18}/></button>)}</div></article></div>
 </div>
}
export function PageIntro({page,go}:{page:ClubPage;go:(p:ClubPage)=>void}){
 return <><a href="/" className="pro-back" onClick={e=>navClick(e,'inicio',go)}><ArrowLeft size={16}/> Inicio</a>{page!=='relampagos'&&<div className="pro-page-title"><div><span>{groups.find(g=>g.items.some(p=>p.id===page))?.name||'Estudio'}</span><h1>{pageNames[page]}</h1></div><div className="pro-title-marker"><ArrowDownRight size={26}/></div></div>}</>
}
