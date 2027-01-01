import {useEffect,useMemo,useState} from 'react';
import {CalendarDays, ChevronRight, Clock3, LayoutGrid, ListFilter, RefreshCw, ShieldCheck, Trophy, Users, Zap} from 'lucide-react';
import './Lightning.css';

type Match={a:string|null;b:string|null;score:number[]|null;source?:string;winner:string|null;bye:boolean;time:string};
type Standing={team:string;pj:number;g:number;e:number;p:number;gf:number;gc:number;dg:number;pts:number};
type Cup={name:string;teams?:string[];rounds:Match[][]};
type Group={name:string;teams:string[];standings:Standing[]};
type Progress={played:number;total:number;verified:number;status:'finished'|'playing'|'scheduled'};
type Tournament={id:string;name:string;date:string;start:string;close:string;teams:string[];rounds?:Match[][];league?:Match[][];cups?:Cup[];sizes?:number[];standings?:Standing[];groups?:Group[];progress?:Progress;linked_teams?:string[]};
type Tab='overview'|'calendar'|'table'|'bracket'|'teams';
const tabs:{id:Tab;name:string;icon:typeof Zap}[]=[
 {id:'overview',name:'Resumen',icon:LayoutGrid},{id:'calendar',name:'Calendario',icon:CalendarDays},{id:'table',name:'Clasificación',icon:ListFilter},{id:'bracket',name:'Eliminatorias',icon:Trophy},{id:'teams',name:'Equipos',icon:Users}];
const labels:Record<number,string>={1:'Final',2:'Semifinales',4:'Cuartos de final',8:'Octavos de final',16:'Dieciseisavos',32:'Ronda de 64',64:'Ronda de 128'};
const cupNames=['Champions','Europa','Conference'];
function initials(team:string|null){return team?.trim().split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase()||'–'}
function dateLabel(date:string){const d=new Date(date+'T12:00:00');return isNaN(d.getTime())?date:d.toLocaleDateString('es-ES',{weekday:'long',day:'numeric',month:'long'})}
function matchTime(m:Match){return m.time.slice(11,16)||'Por determinar'}
function allCups(t:Tournament):Cup[]{return t.cups||(t.rounds?[{name:'Eliminatorias',rounds:t.rounds}]:[])}
function roundsOf(t:Tournament){return [...(t.league||[]),...allCups(t).flatMap(c=>c.rounds)]}
function progressOf(t:Tournament):Progress{
 if(t.progress)return t.progress;
 const ms=roundsOf(t).flat().filter(m=>!m.bye&&m.a&&m.b),played=ms.filter(m=>m.score!=null).length;
 const cups=allCups(t);
 return {total:ms.length,played,verified:ms.filter(m=>m.score&&(m.source==='EA'||m.source==='EA_MONID')).length,status:cups.length&&cups.every(c=>c.rounds[c.rounds.length-1]?.[0]?.winner)?'finished':played?'playing':'scheduled'};
}
function destination(t:Tournament,i:number,groupSize?:number){
 if(groupSize)return i<2?0:(groupSize===8?[4,5]:[2,3]).includes(i)?1:-1;
 return (t.sizes||[]).findIndex((_,j)=>i<(t.sizes||[]).slice(0,j+1).reduce((a,b)=>a+b,0));
}
function TeamMark({team}:{team:string|null}){return <span className="lt-mark" aria-hidden="true">{initials(team)}</span>}
function MatchCard({m,linked}:{m:Match;linked:Set<string>}){
 const verified=m.source==='EA'||m.source==='EA_MONID',ready=m.a&&m.b,finished=m.score!=null;
 const status=m.bye?'Pase directo':finished?verified?'EA verificado':'Resultado manual':ready&&linked.has(m.a!)&&linked.has(m.b!)?'Clubes vinculados':'Pendiente';
 return <article className={'lt-game '+(finished?'lt-played':'')}>
  <div className="lt-game-meta"><span><Clock3 size={12}/>{matchTime(m)}</span><span className={'lt-match-state '+(verified?'lt-green':'')}>{verified&&<ShieldCheck size={12}/>} {status}</span></div>
  <div className="lt-game-main">
   <div className={'lt-side '+(m.winner===m.a&&m.a?'lt-winner':'')}><TeamMark team={m.a}/><strong>{m.a||'Por determinar'}</strong></div>
   <div className="lt-score">{finished?<><b>{m.score![0]}</b><span>:</span><b>{m.score![1]}</b></>:<span>{m.bye?'✓':'VS'}</span>}</div>
   <div className={'lt-side '+(m.winner===m.b&&m.b?'lt-winner':'')}><TeamMark team={m.b}/><strong>{m.b||(m.bye?'Pase directo':'Por determinar')}</strong></div>
  </div>
 </article>
}
function StandingsTable({t,rows,group,compact=false}:{t:Tournament;rows:Standing[];group?:Group;compact?:boolean}){
 return <section className="lt-panel lt-standing"><header><div><h3>{group?.name||'Clasificación general'}</h3><span>{rows.length} equipos</span></div><span className="lt-muted">Pts · DG · GF · G</span></header>
  <div className="lt-scroll"><table><thead><tr>{['#','Equipo','PJ','G','E','P','GF','GC','DG','PTS','Destino'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>
  {rows.slice(0,compact?4:rows.length).map((x,i)=>{const k=destination(t,i,group?.teams.length);return <tr key={x.team}>
    <td className={'lt-rank lt-rank-'+k}>{i+1}</td><td><span className="lt-team-cell"><TeamMark team={x.team}/><strong>{x.team}</strong></span></td><td>{x.pj}</td><td>{x.g}</td><td>{x.e}</td><td>{x.p}</td><td>{x.gf}</td><td>{x.gc}</td><td>{x.dg>0?'+':''}{x.dg}</td><td className="lt-points">{x.pts}</td><td>{k>=0?<span className={'lt-destination lt-cup-'+k}>{cupNames[k]}</span>:<span className="lt-muted">—</span>}</td>
  </tr>})}
  </tbody></table></div>
 </section>
}
function Bracket({cup,index,linked}:{cup:Cup;index:number;linked:Set<string>}){
 const champion=cup.rounds[cup.rounds.length-1]?.[0]?.winner;
 return <section className={'lt-panel lt-bracket lt-cup-panel-'+index}><header><div className="lt-cup-title"><Trophy size={22}/><div><h3>{cup.name}</h3><span>{cup.teams?.length?cup.teams.length+' clasificados':'Cuadro de competición'}</span></div></div>{champion&&<div className="lt-champ"><Trophy size={15}/><span>Campeón</span><strong>{champion}</strong></div>}</header>
  <div className="lt-bracket-grid">{cup.rounds.map((round,r)=><div className="lt-bracket-round" key={r} ><h4>{labels[round.length]||'Ronda '+(r+1)}</h4><div className="lt-bracket-games">{round.map((m,i)=><div className="lt-bracket-card" key={i}><div className="lt-game-meta"><span>{matchTime(m)}</span><span className={m.source==='EA'||m.source==='EA_MONID'?'lt-green':''}>{m.score?(m.source==='EA'||m.source==='EA_MONID'?'EA ✓':'Manual'):m.bye?'Pase directo':m.a&&m.b&&linked.has(m.a)&&linked.has(m.b)?'Vinculado':'Pendiente'}</span></div>
   {[m.a,m.b].map((team,j)=><div key={j} className={'lt-bracket-team '+(team&&team===m.winner?'lt-winner':'')}><TeamMark team={team}/><strong>{team||(m.bye?'Pase directo':'Por determinar')}</strong><b>{m.score?.[j]??'–'}</b></div>)}</div>)}</div></div>)}</div>
 </section>
}
export function Lightning({isAdmin}:{isAdmin:boolean}){
 const [items,setItems]=useState<Tournament[]>([]),[selected,setSelected]=useState(''),[status,setStatus]=useState('Cargando torneos…');
 const [tab,setTab]=useState<Tab>('overview'),[query,setQuery]=useState(''),[round,setRound]=useState('all'),[updated,setUpdated]=useState(''),[busy,setBusy]=useState(false),[reload,setReload]=useState(0),[backend,setBackend]=useState('');
 useEffect(()=>{let alive=true;let inFlight=false;const controller=new AbortController();async function refresh(){if(inFlight)return;inFlight=true;if(alive)setBusy(true);try{
  const r=await fetch('/api/relampagos',{cache:'no-store',signal:controller.signal});if(!r.ok)throw Error();const d=await r.json();if(!Array.isArray(d.tournaments))throw Error();
  if(alive){setItems(d.tournaments);setStatus('');setUpdated(new Date().toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Madrid'}));if(typeof d.backend_origin==='string'){try{const u=new URL(d.backend_origin);if(u.protocol==='https:'&&!u.username&&!u.password)setBackend(u.origin)}catch{/* optional proxy origin */}}}
 }catch{if(alive)setStatus('No se pudo actualizar. Se conserva la última información disponible.')}finally{inFlight=false;if(alive)setBusy(false)}}void refresh();const timer=setInterval(()=>void refresh(),30000);return()=>{alive=false;controller.abort();clearInterval(timer)}},[reload]);
 const t=items.find(x=>x.id===selected)||items[0];const p=t?progressOf(t):null;
 const linked=useMemo(()=>new Set(t?.linked_teams||[]),[t]);
 const cups=t?allCups(t):[],percent=p?.total?Math.round(p.played*100/p.total):0;
 const sourceBase=location.hostname.endsWith('pages.dev')?(backend||'https://los-intocables.onrender.com'):'';
 const champions=cups.flatMap(c=>{const winner=c.rounds[c.rounds.length-1]?.[0]?.winner;return winner?[{cup:c.name,winner}]:[]});
 const days=t?.league||[],rounds=days.map((matches,index)=>({id:String(index),title:'Jornada '+(index+1),matches}));
 const upcoming=[...rounds.flatMap(r=>r.matches),...cups.flatMap(c=>c.rounds.flat())].filter(m=>!m.score&&m.a&&m.b).sort((a,b)=>a.time.localeCompare(b.time));
 const recent=(t?roundsOf(t).flat():[]).filter(m=>m.score!=null).sort((a,b)=>b.time.localeCompare(a.time)).slice(0,4);
 const filterMatch=(m:Match)=>!query.trim()||[m.a,m.b].some(name=>name?.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
 const tables=t?.groups?.length?t.groups.map(g=>({rows:g.standings,group:g})):t?.standings?[{rows:t.standings,group:undefined}]:[];
 const activeRound=rounds.find(r=>r.matches.some(m=>!m.score));
 const resetFilters=()=>{setQuery('');setRound('all')};
 const selectTab=(id:Tab)=>{setTab(id);resetFilters()};
 return <section className="li-lightning">
  <div className="lt-hero">
   <div className="lt-hero-content"><div className="lt-brand"><span className="lt-bolt"><Zap size={24} fill="currentColor"/></span><span>LOS INTOCABLES FC<small>RELÁMPAGOS</small></span></div>
    <div className="lt-status"><span className={'lt-dot '+(status?'lt-offline':p?.status==='finished'?'lt-ended':p?.status==='playing'?'lt-live':'')}/>{status&&!items.length?'Sin conexión':p?.status==='finished'?'Torneo finalizado':p?.status==='playing'?'En competición':t?'Programado':'Centro de competición'}</div>
    <h1>{t?.name||'Torneos Relámpago'}</h1>
    {t&&<div className="lt-event-meta"><span><CalendarDays size={16}/> {dateLabel(t.date)}</span><span><Clock3 size={16}/> {t.start} h · Madrid</span><span><Users size={16}/> {t.teams.length} equipos</span></div>}
    <div className="lt-actions"><a className="lt-primary" href={sourceBase+'/perfil'}>Área de capitanes <ChevronRight size={16}/></a>{(isAdmin||location.hostname.endsWith('pages.dev'))&&<a className="lt-secondary" href={sourceBase+'/admin/relampagos'}>Organización <ChevronRight size={15}/></a>}</div>
   </div>
   {t&&p?<div className="lt-command"><div className="lt-command-head"><span>PROGRESO DEL TORNEO</span><Trophy size={20}/></div><div className="lt-command-value">{p.played}<small> / {p.total}</small></div><span className="lt-muted">Partidos con resultado · {percent}%</span><div className="lt-progress" role="progressbar" aria-label="Progreso" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><div style={{width:percent+'%'}}/></div><div className="lt-command-meta"><div><ShieldCheck size={16}/><span><b>{p.verified}</b> resultados EA</span></div><div><Users size={16}/><span><b>{linked.size}/{t.teams.length}</b> vinculados</span></div></div></div>:<div className="lt-hero-trophy" aria-hidden="true"><Trophy size={120} strokeWidth={1}/></div>}
  </div>
  <div className="lt-toolbar"><label className="lt-select-label"><span>Torneo</span><select value={t?.id||''} onChange={e=>{setSelected(e.target.value);setTab('overview');resetFilters()}} disabled={!items.length} aria-label="Seleccionar torneo">{items.length?items.map(x=><option key={x.id} value={x.id}>{x.name} · {x.date}</option>):<option value="">Sin torneos publicados</option>}</select></label><div className="lt-refresh-info"><span>{updated?'Actualizado '+updated+' h':'Sin actualizar'}</span><button className="lt-secondary" type="button" disabled={busy} onClick={()=>setReload(n=>n+1)}><RefreshCw className={busy?'lt-spin':''} size={16}/> {busy?'Actualizando':'Actualizar'}</button></div></div>
  {status&&<p className="lt-notice" role="status">{status}</p>}{!t&&!status&&<article className="lt-panel lt-empty"><Trophy size={32}/><h3>Próximamente</h3><p>Los torneos aparecerán aquí cuando la organización los publique.</p></article>}
  {t&&p&&<>
   <nav className="lt-tabs" aria-label="Secciones del torneo">{tabs.filter(x=>x.id!=='table'||!!t.league).map(x=><button type="button" key={x.id} aria-pressed={tab===x.id} className={tab===x.id?'lt-active':''} onClick={()=>selectTab(x.id)}><x.icon size={17}/><span>{x.name}</span></button>)}</nav>
   {tab==='overview'&&<>
    {champions.length>0&&<div className="lt-champion-grid">{champions.map(c=><article key={c.cup} className="lt-champion-card"><Trophy size={32}/><div><small>{c.cup} · Campeón</small><h3>{c.winner}</h3></div></article>)}</div>}
    <div className="lt-overview-grid"><section className="lt-panel"><header><div><h3>{upcoming.length?'Próxima jornada':'Últimos encuentros'}</h3><span>{upcoming.length?(activeRound?.title||'Eliminatorias')+' · '+matchTime(upcoming[0])+' h':recent.length?'Resultados registrados':'Sin partidos registrados'}</span></div><button className="lt-text-button" onClick={()=>selectTab('calendar')}>Calendario <ChevronRight size={15}/></button></header><div className="lt-match-list">{(upcoming.length?upcoming.slice(0,4):recent).map((m,i)=><MatchCard m={m} linked={linked} key={i}/>)}{!upcoming.length&&!recent.length&&<p className="lt-muted">Los encuentros aparecerán al publicar el cuadro.</p>}</div></section>
    <section className="lt-panel"><header><div><h3>Información</h3><span>Organización del torneo</span></div></header><dl className="lt-info"><div><dt>Inscripciones</dt><dd>Cierre {t.close} h</dd></div><div><dt>Formato</dt><dd>{t.groups?.length?'Grupos A/B':t.league?'Liguilla + copas':'Eliminación directa'}</dd></div><div><dt>Fase inicial</dt><dd>{days.length?days.length+' jornadas':'—'}</dd></div><div><dt>Copas</dt><dd>{t.groups?.length?'Champions · Europa':cups.length?cups.map(c=>c.name.replace(' League','')).join(' · '):(t.sizes?.length||0)+' competiciones'}</dd></div><div><dt>Última consulta web</dt><dd>{updated||'Pendiente'}</dd></div></dl><div className="lt-verification"><ShieldCheck size={23}/><div><b>Actas de EA Clubs</b><p>Resultados verificados por ID de club y partido; los marcadores manuales se identifican por separado.</p></div></div></section></div>
    {tables.length>0&&<><div className="lt-heading"><h3>Clasificación</h3><button className="lt-text-button" onClick={()=>selectTab('table')}>Ver completa <ChevronRight size={15}/></button></div><div className="lt-tables">{tables.map((x,i)=><StandingsTable key={i} t={t} rows={x.rows} group={x.group} compact/>)}</div></>}
   </>}
   {tab==='calendar'&&<section><div className="lt-heading"><h3>Calendario y resultados</h3><div className="lt-filters"><input placeholder="Buscar equipo" aria-label="Buscar equipo" value={query} onChange={e=>setQuery(e.target.value)}/><select aria-label="Jornada" value={round} onChange={e=>setRound(e.target.value)}><option value="all">Todas las jornadas</option>{rounds.map(r=><option key={r.id} value={r.id}>{r.title}</option>)}{cups.length>0&&<option value="cups">Eliminatorias</option>}</select></div></div>
    {rounds.filter(r=>round==='all'||round===r.id).map(r=><section className="lt-panel lt-day" key={r.id}><header><div><h3>{r.title}</h3><span>{r.matches.filter(m=>m.score!=null).length}/{r.matches.length} resultados · {r.matches[0]?.time.replace('T',' · ')}</span></div></header><div className="lt-calendar-grid">{r.matches.filter(filterMatch).map((m,i)=><MatchCard key={i} m={m} linked={linked}/>)}</div>{!r.matches.some(filterMatch)&&<p className="lt-muted">No hay encuentros que coincidan.</p>}</section>)}
    {(round==='all'||round==='cups')&&cups.map(c=><section className="lt-panel lt-day" key={c.name}><header><h3>{c.name}</h3></header>{c.rounds.map((r,i)=><div key={i}><h4>{labels[r.length]||'Ronda'}</h4><div className="lt-calendar-grid">{r.filter(filterMatch).map((m,j)=><MatchCard key={j} m={m} linked={linked}/>)}</div></div>)}</section>)}
   </section>}
   {tab==='table'&&<><div className="lt-heading"><h3>Clasificación · {days.length} jornadas</h3><span className="lt-muted">Puntos, diferencia de goles, goles a favor, victorias, sorteo inicial.</span></div><div className="lt-tables">{tables.map((x,i)=><StandingsTable key={i} t={t} rows={x.rows} group={x.group}/>)}</div></>}
   {tab==='bracket'&&<><div className="lt-heading"><h3>Camino a la final</h3></div>{cups.length?cups.map((c,i)=><Bracket key={c.name} cup={c} index={i} linked={linked}/>):<article className="lt-panel lt-empty"><Trophy size={36}/><h3>El cuadro está pendiente</h3><p>Se generará cuando finalicen todos los encuentros de la fase inicial.</p></article>}</>}
   {tab==='teams'&&<><div className="lt-heading"><h3>Equipos inscritos · {t.teams.length}</h3><input className="lt-team-search" aria-label="Buscar equipo inscrito" placeholder="Buscar equipo" value={query} onChange={e=>setQuery(e.target.value)}/></div><div className="lt-teams">{t.teams.filter(x=>x.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())).map(x=><article key={x}><TeamMark team={x}/><div><strong>{x}</strong><small>{t.groups?.find(g=>g.teams.includes(x))?.name||'Participante'}</small></div><span className={linked.has(x)?'lt-green':'lt-muted'}>{linked.has(x)?<ShieldCheck size={18}/>:<span>Sin vincular</span>}</span></article>)}</div></>}
  </>}
 </section>
}
