import {useEffect,useMemo,useState} from 'react';
import {type ArchivedMatch,type PlayedMatch,type PlayerLine,type PlayerTotals,normalizeArchive,summarize,ownPlayers,leaderTotals,filterMatches,leagueNames,result,rating,goals,assists,playerTotals} from './clubPerformanceData';
import './clubPerformance.css';

function useClubArchive(){
 const [matches,setMatches]=useState<ArchivedMatch[]>([]);
 const [state,setState]=useState<'loading'|'ready'|'error'|'stale'>('loading');
 const [checked,setChecked]=useState<Date|null>(null);
 useEffect(()=>{
  let active=true,running=false,received=false;
  let controller:AbortController|undefined;
  const load=async()=>{
   if(running)return;running=true;
   controller=new AbortController();
   for(const path of ['/api/stats-archive','/api/matches/detailed']){
    if(!active)break;
    const request=new AbortController();
    const abort=()=>request.abort();
    controller.signal.addEventListener('abort',abort,{once:true});
    const timeout=setTimeout(abort,12000);
    try{
     const r=await fetch(path,{cache:'no-store',signal:request.signal});
     if(!r.ok)throw new Error('HTTP '+r.status);
     const d=await r.json();const rows=normalizeArchive(d?.matches);
     if(active){setMatches(rows);setState('ready');setChecked(new Date());received=true;}
     running=false;return;
    }catch{ /* fall back to the existing public detailed endpoint */ }
    finally{clearTimeout(timeout);controller.signal.removeEventListener('abort',abort);}
   }
   if(active)setState(received?'stale':'error');running=false;
  };
  void load();const timer=setInterval(()=>void load(),300000);
  return()=>{active=false;controller?.abort();clearInterval(timer)};
 },[]);
 return {matches,state,checked};
}
const date=(v:string)=>!Number.isFinite(Date.parse(v))?'Sin fecha':new Intl.DateTimeFormat('es-ES',{day:'2-digit',month:'short',timeZone:'Europe/Madrid'}).format(new Date(v));
const fullDate=(v:string)=>!Number.isFinite(Date.parse(v))?'Sin fecha':new Intl.DateTimeFormat('es-ES',{day:'2-digit',month:'2-digit',year:'numeric',timeZone:'Europe/Madrid'}).format(new Date(v));
const outcome=(m:PlayedMatch)=>result(m)==='V'?'Victoria':result(m)==='E'?'Empate':'Derrota';
const scoreLabel=(m:PlayedMatch)=>m.home_goals+' – '+m.away_goals;
function Status({state,checked}:{state:string;checked:Date|null}){
 if(state==='loading')return <p role="status" className="cp-muted">Cargando archivo del club…</p>;
 if(state==='error')return <p role="alert" className="cp-muted">El archivo no está disponible. Se volverá a consultar automáticamente.</p>;
 return <p className="cp-muted" role="status">{state==='stale'?'Sin conexión · se conservan los últimos datos. ':''}{checked?'Consultado '+checked.toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Madrid'}):''} · Archivo recuperado, no totales de carrera de EA.</p>
}
function Form({matches}:{matches:PlayedMatch[]}){
 return <div className="cp-form" aria-label="Últimos cinco resultados">{matches.slice(0,5).map(m=><span className={'cp-outcome cp-'+result(m)} title={outcome(m)+' contra '+m.opponent+' · '+scoreLabel(m)+' · '+fullDate(m.played_at)} key={m.id}>{result(m)}</span>)}</div>
}
function MatchRows({matches,onMatches,limit=5}:{matches:PlayedMatch[];onMatches:()=>void;limit?:number}){
 return <><div className="cp-results">{matches.slice(0,limit).map(m=><div className="cp-match" key={m.id}><span className={'cp-outcome cp-'+result(m)} title={outcome(m)}>{result(m)}</span><div><b>{m.opponent}</b><small>{date(m.played_at)} · {leagueNames[m.league||'unassigned']||m.league}</small></div><strong>{scoreLabel(m)}</strong></div>)}</div><button className="cp-link" onClick={onMatches}>Ver todos los partidos →</button></>
}
function KPIs({summary,compact=false}:{summary:ReturnType<typeof summarize>;compact?:boolean}){
 const s=summary,has=s.done.length>0;
 const metrics=[['Partidos con resultado',s.done.length],['Victorias',has?s.wins:'—'],['% Victorias',s.winRate===null?'—':s.winRate+'%'],['Goles a favor',has?s.gf:'—'],['Empates',has?s.draws:'—'],['Derrotas',has?s.losses:'—'],['Goles en contra',has?s.ga:'—'],['Diferencia',has?(s.gf-s.ga>0?'+':'')+(s.gf-s.ga):'—']];
 return <div className={'cp-kpis'+(compact?' cp-compact':'')}>{metrics.slice(0,compact?4:8).map(([label,value])=><div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
}
export function HomePerformance({onOpen,onMatches}:{onOpen:()=>void;onMatches:()=>void}){
 const {matches,state,checked}=useClubArchive();const s=useMemo(()=>summarize(matches),[matches]);
 return <section className="cp cp-home"><header className="cp-header"><div><h2>El pulso del club</h2><p className="cp-muted">Rendimiento del historial registrado</p></div><button className="cp-primary" onClick={onOpen}>Centro de rendimiento →</button></header>{state==='ready'||state==='stale'?<div className="cp-homegrid"><div><KPIs summary={s} compact/>{s.done.length>0&&<div className="cp-homeform"><span>Últimos 5 por fecha</span><Form matches={s.done}/></div>}<Status state={state} checked={checked}/></div><div><h3>Últimos resultados</h3>{s.done.length?<MatchRows matches={s.done} onMatches={onMatches} limit={3}/>:<p className="cp-muted">No hay marcadores registrados.</p>}</div></div>:<Status state={state} checked={checked}/>}</section>
}
function GoalTrend({matches}:{matches:PlayedMatch[]}){
 const rows=matches.slice(0,12).reverse();
 const max=Math.max(1,...rows.flatMap(m=>[m.home_goals,m.away_goals]));
 return <div className="cp-trend"><div className="cp-legend"><span><i/> A favor</span><span><i/> En contra</span></div>{rows.map(m=><div className="cp-goal-row" key={m.id}><div><small>{date(m.played_at)}</small><b title={m.opponent}>{m.opponent}</b></div><div className="cp-pair" aria-label={m.opponent+': '+scoreLabel(m)}><div><i style={{width:m.home_goals/max*100+'%'}}/><span>{m.home_goals}</span></div><div><i style={{width:m.away_goals/max*100+'%'}}/><span>{m.away_goals}</span></div></div></div>)}</div>
}
type RankType={label:string;value:(p:PlayerTotals)=>number;eligible:(p:PlayerTotals)=>boolean;format:(p:PlayerTotals)=>string;coverage:(p:PlayerTotals)=>string};
const ranks:RankType[]=[
 {label:'Goleadores',value:p=>p.goals,eligible:p=>p.goalGames>0&&p.goals>0,format:p=>String(p.goals),coverage:p=>p.goalGames+' PJ con dato'},
 {label:'Asistentes',value:p=>p.assists,eligible:p=>p.assistGames>0&&p.assists>0,format:p=>String(p.assists),coverage:p=>p.assistGames+' PJ con dato'},
 {label:'Mejor valoración',value:p=>p.rating??0,eligible:p=>p.ratings>=3,format:p=>p.rating!.toFixed(2),coverage:p=>p.ratings+' valoraciones'},
 {label:'Más partidos',value:p=>p.games,eligible:p=>p.games>0,format:p=>String(p.games),coverage:()=> 'PJ registrados'},
];
export function ClubPerformance({onPlayer,onMatches}:{onPlayer:(name:string)=>void;onMatches:()=>void}){
 const {matches,state,checked}=useClubArchive();
 const [league,setLeague]=useState('all'),[days,setDays]=useState('all');
 const rows=useMemo(()=>filterMatches(matches,league,days),[matches,league,days,checked]);
 const s=useMemo(()=>summarize(rows),[rows]);
 const players=useMemo(()=>leaderTotals(rows),[rows]);
 const covered=rows.filter(m=>ownPlayers(m).length>0).length;
 const options=[...new Set(matches.map(m=>m.league||'unassigned'))].sort();
 return <section className="cp cp-full"><div className="cp-toolbar"><label>Competición<select value={league} onChange={e=>setLeague(e.target.value)}><option value="all">Todas</option>{options.map(key=><option key={key} value={key}>{leagueNames[key]||key}</option>)}</select></label><label>Periodo<select value={days} onChange={e=>setDays(e.target.value)}><option value="all">Todo el archivo</option><option value="30">Últimos 30 días</option><option value="7">Últimos 7 días</option></select></label></div><Status state={state} checked={checked}/>{(state==='ready'||state==='stale')&&<><KPIs summary={s}/><div className="cp-coverage">{rows.length} partidos recuperados · {s.done.length} con marcador · {covered} con jugadores propios · {players.length} jugadores identificados</div>{s.done.length>0?<><div className="cp-grid"><section className="cp-panel"><h3>Balance de resultados</h3><div className="cp-win"><strong>{s.winRate}%</strong><span>victorias</span></div><div className="cp-balance" role="img" aria-label={s.wins+' victorias, '+s.draws+' empates, '+s.losses+' derrotas'}>{[s.wins,s.draws,s.losses].map((n,i)=><div key={i} style={{width:n/s.done.length*100+'%'}}/>)}</div><div className="cp-breakdown"><span>V {s.wins}</span><span>E {s.draws}</span><span>D {s.losses}</span></div><div className="cp-homeform"><span>Forma reciente por fecha</span><Form matches={s.done}/></div><h4>Récords del archivo</h4><div className="cp-records"><div><span>Mayor victoria</span><strong>{s.biggestWin?scoreLabel(s.biggestWin):'—'}</strong>{s.biggestWin&&<small>{s.biggestWin.opponent} · {fullDate(s.biggestWin.played_at)}</small>}</div><div><span>Racha máxima registrada</span><strong>{s.longest===null?'—':s.longest+' V'}</strong><small>{s.longest===null?'Hay partidos sin hora exacta el mismo día':'Victorias consecutivas del historial'}</small></div><div><span>Porterías a cero</span><strong>{s.cleanSheets}</strong></div><div><span>Promedio de goles</span><strong>{(s.gf/s.done.length).toFixed(2)}</strong><small>Por partido con marcador</small></div></div></section><section className="cp-panel"><h3>Evolución goleadora</h3><p className="cp-muted">Últimos {Math.min(s.done.length,12)} marcadores del periodo, por fecha (orden aproximado si falta la hora)</p><GoalTrend matches={s.done}/></section></div><section className="cp-panel"><h3>Últimos resultados</h3><MatchRows matches={s.done} onMatches={onMatches}/></section></>:<p className="cp-muted">No hay marcadores en el periodo seleccionado.</p>}<section className="cp-panel"><h3>Líderes individuales</h3><p className="cp-muted">Solo jugadores de Los Intocables registrados en el periodo · valoración con mínimo 3 notas. Los partidos sin dato no cuentan como cero.</p><div className="cp-leaders">{ranks.map(rank=>{const top=players.filter(rank.eligible).sort((a,b)=>rank.value(b)-rank.value(a)||a.name.localeCompare(b.name)).slice(0,5);return <div key={rank.label}><h4>{rank.label}</h4>{top.length?top.map((p,i)=><button className="cp-rank" key={p.name} onClick={()=>onPlayer(p.name)}><span>{i+1}</span><div><b>{p.name}</b><small>{rank.coverage(p)}</small></div><strong>{rank.format(p)}</strong></button>):<p className="cp-muted">Sin datos suficientes</p>}</div>})}</div></section></>}</section>
}
export function PlayerProgress({name,lines}:{name:string;lines:PlayerLine[]}){
 const [metric,setMetric]=useState<'rating'|'goals'|'assists'>('rating');
 if(!lines.length)return null;
 const totals=playerTotals(name,lines);
 const metrics={rating,goals,assists};
 const samples=[...lines].sort((a,b)=>Date.parse(a.game.played_at)-Date.parse(b.game.played_at)).slice(-15).map(l=>({game:l.game,value:metrics[metric](l.p)}));
 const max=metric==='rating'?10:Math.max(1,...samples.map(s=>s.value??0));
 const badges=[{label:'Goleador',detail:'Primer gol registrado',earned:totals.goals>0},{label:'Hat-trick',detail:'3+ goles en un partido',earned:totals.hatTricks>0},{label:'Asistente',detail:'10 asistencias registradas',earned:totals.assists>=10},{label:'Veterano',detail:'25 partidos registrados',earned:totals.games>=25},{label:'Partido perfecto',detail:'Valoración 10,0',earned:totals.maxRating===10}];
 return <section className="cp cp-player"><header className="cp-header"><div><h3>Progresión de {name}</h3><p className="cp-muted">Últimos {samples.length} partidos del archivo individual, no datos de carrera.</p></div><label className="cp-metric">Estadística<select value={metric} onChange={e=>setMetric(e.target.value as typeof metric)}><option value="rating">Valoración</option><option value="goals">Goles</option><option value="assists">Asistencias</option></select></label></header><div className="cp-samples">{samples.map(({game,value})=><div key={game.id} title={game.opponent+' · '+fullDate(game.played_at)+' · '+(value===null?'Sin dato':value)}><strong>{value===null?'—':metric==='rating'?value.toFixed(1):value}</strong><div><i className={value===null?'missing':''} style={{height:value===null?'0%':value/max*100+'%'}}/></div><small>{date(game.played_at)}</small></div>)}</div><h4>Logros del archivo</h4><div className="cp-badges">{badges.map(b=><div key={b.label} className={b.earned?'earned':''}><span>{b.earned?'✓':'○'}</span><div><b>{b.label}</b><small>{b.detail}</small><small>{b.earned?'Desbloqueado':'Sin confirmar'}</small></div></div>)}</div></section>
}
