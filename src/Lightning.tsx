import {useEffect,useState,type CSSProperties} from 'react';
import {Trophy} from 'lucide-react';
import bracketStyle from './lightningBracket.css?inline';
import groupStyle from './lightningGroups.css?inline';
import clubCrest from '../escudo-256.png';
type Match={a:string|null;b:string|null;score:number[]|null;source?:string;reset_review?:boolean;winner:string|null;bye:boolean;time:string};
type Standing={team:string;pj:number;g:number;e:number;p:number;gf:number;gc:number;dg:number;pts:number};
type Cup={name:string;teams:string[];rounds:Match[][]};
type Slot=[number,number]|null;
type GroupPlan={name:string;pairs:[Slot,Slot][]};
type Tournament={id:string;format?:string;group_plan?:GroupPlan[];group_number?:number;tier?:string;name:string;date:string;start:string;close:string;teams:string[];rounds?:Match[][];league?:Match[][];cups?:Cup[];sizes?:number[];standings?:Standing[];groups?:string[][];group_standings?:Standing[][]};
const planFor=(t:Tournament):GroupPlan[]=>t.group_plan||[{name:'Eliminatorias',pairs:[[[0,0],[1,1]],[[1,0],[0,1]]]}];
const slotName=(slot:Slot)=>slot?String(slot[1]+1)+'.º Grupo '+String.fromCharCode(65+slot[0]):null;
const slotMatch=(a:string|null,b:string|null):Match=>({a,b,score:null,winner:null,bye:b===null,time:''});
const previewFor=(plan:GroupPlan):Match[][]=>{
 const first=plan.pairs.map(([a,b])=>slotMatch(slotName(a),slotName(b)));
 return first.length===2?[first,[slotMatch('Ganador semifinal 1','Ganador semifinal 2')]]:[first];
};
const destination=(t:Tournament,gi:number,rank:number)=>planFor(t).findIndex(p=>p.pairs.some(pair=>pair.some(slot=>slot?.[0]===gi&&slot?.[1]===rank)));
type ClubLogo={club_id:string;urls:string[]};
type Logos=Record<string,ClubLogo>;
type EAOption={id:string;score:number[];time:string;eligible:boolean;ambiguous:boolean;reason:string};
type SearchResult={status:string;message:string;options?:EAOption[];version?:string};
type ReportAccess={authenticated:boolean;admin:boolean;allowed:string[];csrf:string|null;versions?:Record<string,string>};
const backend=location.hostname.endsWith('pages.dev')?'https://p01--los-intocables-fc--rms4yk6fyczc.code.run':'';
const matchUrl=(tid:string,cup:number,r:number,i:number)=>`${backend}/relampagos/partido/${encodeURIComponent(tid)}/${cup}/${r}/${i}`;
function TeamCrest({team,logos,compact=false}:{team:string|null;logos:Logos;compact?:boolean}){
 const entry=team?logos[team]:undefined;
 const urls=entry?.club_id==='5360'?[clubCrest,...(entry.urls||[])]:entry?.urls||[];
 const identity=urls.join('|');const [index,setIndex]=useState(0);
 useEffect(()=>setIndex(0),[identity]);
 const initials=(team||'').trim().split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase()||'–';
 return urls[index]?<img className={'lt-crest'+(compact?' compact':'')} src={urls[index]} alt="" decoding="async" onError={()=>setIndex(v=>v+1)}/>:<span aria-hidden="true" className={'lt-crest lt-crest-fallback'+(compact?' compact':'')} title={team?'Escudo no disponible':undefined}>{initials}</span>;
}
function TeamName({team,logos,compact=false}:{team:string|null;logos:Logos;compact?:boolean}){
 return <span className={'lt-team-identity'+(compact?' compact':'')}><TeamCrest team={team} logos={logos} compact={compact}/><span>{team||'Por determinar'}</span></span>;
}
type KnockoutCard={label:string;final?:boolean;placeholder?:boolean};
function FixtureCard({t,m,cup,r,i,logos,access,onSync,knockout,schedule=false}:{t:Tournament;m:Match;cup:number;r:number;i:number;logos:Logos;access:ReportAccess|null;onSync:()=>void;knockout?:KnockoutCard;schedule?:boolean}){
 const [busy,setBusy]=useState(false),[notice,setNotice]=useState<SearchResult|null>(null);
 const [chosen,setChosen]=useState('');
 const key=`${cup}/${r}/${i}`,url=matchUrl(t.id,cup,r,i);
 const allowed=Boolean(access?.allowed.includes(key)&&access.csrf);
 const showSync=Boolean(!knockout?.placeholder&&m.a&&m.b&&!m.bye&&(!access?.authenticated||allowed));
 async function sync(matchId?:string){
  if(busy)return;
  if(!allowed||!access?.csrf){location.href=url;return;}
  const version=notice?.version;
  setBusy(true);
  if(!matchId){setNotice(null);setChosen('');}
  try {
   const body=new URLSearchParams({csrf:access.csrf,mode:'list'});
   if(matchId&&version){body.set('match_id',matchId);body.set('version',version);}
   const response=await fetch(url+'/buscar',{method:'POST',credentials:'same-origin',headers:{Accept:'application/json'},body});
   if(!response.ok){if(response.status===401||response.status===403){setNotice({status:'error',message:'No tienes permiso para sincronizar este partido.'});return;}throw Error('EA unavailable');}
   const data:SearchResult=await response.json();if(typeof data.message!=='string')throw Error('Bad response');
   setNotice(data);setChosen('');if(data.status==='synced'||data.status==='already')onSync();
  }
  catch{setNotice({status:'error',message:'EA no disponible. Inténtalo de nuevo o haz el reporte manual.'});}
  finally{setBusy(false);}
 }
 async function reset(){
  if(busy||!access?.admin||!access.csrf||!access.versions?.[key])return;
  if(!window.confirm('¿Reiniciar este resultado? Se vaciará el marcador y se recalcularán los cruces afectados.'))return;
  setBusy(true);setNotice(null);
  try{const response=await fetch(url+'/reiniciar',{method:'POST',credentials:'same-origin',headers:{Accept:'application/json'},body:new URLSearchParams({csrf:access.csrf,version:access.versions[key],score:JSON.stringify(m.score)})});if(!response.ok){setNotice({status:'error',message:response.status===409?'El resultado ha cambiado. Actualiza la página e inténtalo otra vez.':'No se ha podido reiniciar el resultado.'});return;}const data=await response.json();setNotice(data);onSync();}
  catch{setNotice({status:'error',message:'No se ha podido reiniciar. Comprueba la conexión.'});}finally{setBusy(false);}
 }
 const resetButton=Boolean(access?.admin&&access.versions?.[key]&&m.score&&!knockout?.placeholder&&!m.bye)&&<button type="button" className="lt-reset-button" disabled={busy} onClick={reset} aria-label={`Reiniciar resultado ${m.a} contra ${m.b}`}>Reiniciar</button>;
 const source=m.reset_review?'Pendiente de revisión':m.source==='EA'?'✓ EA verificado':m.score?'Manual':'Por disputar';
 const syncButton=showSync&&<button type="button" className="lt-sync-button" onClick={()=>sync()} disabled={busy} aria-busy={busy} aria-label={`Sincronizar ${m.a} contra ${m.b}`}>{busy?'Buscando…':'Sincronizar'}</button>;
 const actions=(syncButton||resetButton)&&<div className="lt-fixture-actions">{syncButton}{resetButton}</div>;
 const feedback=notice&&<div role="status" className={'lt-sync-feedback '+(['synced','already','reset'].includes(notice.status)?'ok':'')}><span>{notice.message}</span>{notice.status==='choices'&&!!notice.options?.length&&<div className="lt-ea-picker" style={{display:'grid',gap:8,width:'100%'}}><label htmlFor={'ea-'+t.id+'-'+key}>Partidos EA encontrados</label><select id={'ea-'+t.id+'-'+key} value={chosen} onChange={e=>setChosen(e.target.value)} disabled={busy} style={{width:'100%',minWidth:0,maxWidth:'100%',padding:8,background:'#131b28',color:'#fff',border:'1px solid #d5b36c66',borderRadius:8}}><option value="">Selecciona un encuentro</option>{notice.options.map(o=><option key={o.id} value={o.id} disabled={!o.eligible}>{o.time.slice(0,16).replace('T',' ')} · {o.score.join(' : ')} · ID {o.id} · {o.reason}</option>)}</select>{chosen&&<small>{notice.options.find(o=>o.id===chosen)?.reason}</small>}<button type="button" className="lt-sync-button" disabled={!chosen||busy} onClick={()=>sync(chosen)}>Confirmar encuentro</button></div>}{notice.status!=='synced'&&notice.status!=='already'&&<a href={url+'#reportes'}>Reporte manual / ver partido</a>}</div>;
 if(knockout){
  const final=!!knockout.final;
  const team=(name:string|null,index:number)=>{
   const winner=Boolean(name&&m.winner===name);
   return <span className={'lt-ko-team'+(winner?' is-winner':'')}>{knockout.placeholder?<span className="lt-crest lt-crest-fallback" aria-hidden="true">?</span>:<TeamCrest team={name} logos={logos}/>}<span className="lt-ko-team-name">{name||(m.bye?'—':'Por determinar')}{winner&&<small>{final?'Campeón':'Clasificado'}</small>}</span><b className="lt-ko-score">{m.score?.[index]??'–'}</b></span>
  };
  const contents=<>{team(m.a,0)}{team(m.b,1)}<span className="lt-ko-match-foot"><span className={m.source==='EA'&&!m.reset_review?'lt-ea-ok':''}>{m.bye?'Pase directo':source}</span>{!knockout.placeholder&&<span className="lt-ko-detail">Ver partido ↗</span>}</span></>;
  return <article className={'lt-ko-card'+(final?' is-final':'')+(m.winner?' is-complete':'')}><div className="lt-ko-card-top"><div><strong>{knockout.label}</strong>{m.time&&<time dateTime={m.time}>{m.time.slice(11,16)} h</time>}</div>{actions}</div>{knockout.placeholder?<div className="lt-ko-match-link">{contents}</div>:<a className="lt-ko-match-link" href={url} aria-label={`Ver partido ${m.a||'Pendiente'} contra ${m.b||'Pendiente'}`}>{contents}</a>}{feedback}</article>
 }
 if(schedule)return <article className={`lt-schedule-match ${m.reset_review?'is-review':''}`}>
  <a className="lt-schedule-link" href={url} aria-label={`Ver partido ${m.a||'Pendiente'} contra ${m.b||'Pendiente'}`}>
   <div className="lt-schedule-team"><TeamCrest team={m.a} logos={logos}/><strong>{m.a||'Pendiente'}</strong></div>
   <div className="lt-schedule-score"><time dateTime={m.time}>{m.time.slice(11,16)} h</time><b>{m.score?<><span>{m.score[0]}</span><i>:</i><span>{m.score[1]}</span></>:'VS'}</b><small className={m.source==='EA'&&!m.reset_review?'lt-ea-ok':''}>{source}</small></div>
   <div className="lt-schedule-team"><TeamCrest team={m.b} logos={logos}/><strong>{m.b||'Pendiente'}</strong></div>
  </a><footer><a href={url}>Ver partido ↗</a>{actions}</footer>{feedback}</article>
 return <div className={'lt-fixture-card' +(showSync?' has-sync':'')}>
  <a className="lt-fixture" href={url} aria-label={`Ver partido ${m.a||'Pendiente'} contra ${m.b||'Pendiente'}`}><strong><TeamName team={m.a} logos={logos}/></strong><span className="lt-result"><b>{m.score?m.score.join(' : '):'VS'}</b><small>{m.time.slice(11,16)}</small><small className={m.source==='EA'&&!m.reset_review?'lt-ea-ok':''}>{source}</small></span><strong><TeamName team={m.b} logos={logos}/></strong></a>
  {actions}
  {feedback}
 </div>
}
const labels:Record<number,string>={1:'Final',2:'Semifinales',4:'Cuartos de final',8:'Octavos de final',16:'Dieciseisavos',32:'Ronda de 64',64:'Ronda de 128'};
function KnockoutBracket({t,name,rounds,cup,logos,access,onSync,placeholder=false}:{t:Tournament;name:string;rounds:Match[][];cup:number;logos:Logos;access:ReportAccess|null;onSync:()=>void;placeholder?:boolean}){
 if(!rounds.length)return null;
 const final=rounds[rounds.length-1]?.[0],champion=final?.winner;
 const finished=rounds.flat().filter(m=>m.score!==null||m.bye).length,total=rounds.flat().length;
 const heading=name.startsWith('GRUPOS')?'Eliminatorias':name;
 const shape=rounds.length===1?' is-one':rounds.length===2?' is-two':' is-many';
 return <section className="lt-knockout" aria-label={heading}>
  <header className="lt-ko-header"><div><h2>{heading}</h2><p>{placeholder?'Cruces previstos según la clasificación de los grupos.':finished+' de '+total+' partidos completados'}</p></div><div className={'lt-ko-status'+(champion?' complete':'')}><span/>{champion?'Finalizado':placeholder?'Pendiente de clasificación':'En competición'}</div></header>
  <div className="lt-ko-scroll" tabIndex={rounds.length>2?0:undefined} aria-label="Cuadro de eliminatorias">
   <div className={'lt-ko-tree'+shape} style={{'--lt-rounds':rounds.length} as CSSProperties}>
    {rounds.map((round,r)=><div className={'lt-ko-stage'+(round.length>1?' has-pairs':'')+(r===rounds.length-1?' is-last':'')} key={r}>
     <h3 className="lt-ko-stage-title">{labels[round.length]||'Ronda'}</h3>
     <div className="lt-ko-stage-body" style={{'--lt-matches':Math.max(1,round.length)} as CSSProperties}>{round.map((m,i)=><div className="lt-ko-slot" key={i}>{r>0&&<span className="lt-ko-incoming" aria-hidden="true"/>}<FixtureCard t={t} m={m} cup={cup} r={r} i={i} logos={logos} access={access} onSync={onSync} knockout={{label:round.length===1?'Gran final':(labels[round.length]||'Partido').replace('Semifinales','Semifinal')+' '+(i+1),final:r===rounds.length-1,placeholder}}/></div>)}</div>
    </div>)}
    <div className="lt-ko-stage lt-ko-podium"><h3 className="lt-ko-stage-title">Campeón</h3><div className="lt-ko-stage-body"><div className="lt-ko-slot"><span className="lt-ko-incoming" aria-hidden="true"/>
     <div className={'lt-ko-winner'+(champion?' has-champion':'')}><div className="lt-ko-medallion">{champion?<TeamCrest team={champion} logos={logos}/>:<Trophy aria-hidden="true" size={64}/>}</div>{champion&&<Trophy className="lt-ko-trophy" aria-hidden="true" size={22}/>}<strong>{champion||'Por decidir'}</strong>{champion?<span className="lt-ko-winner-label">FINAL · {final?.score?.join(' : ')||'RESUELTA'}</span>:<span className="lt-ko-winner-label">GANADOR DE LA FINAL</span>}</div>
    </div></div></div>
   </div>
  </div>
 </section>
}

export function Lightning({isAdmin}:{isAdmin:boolean}){
 const [items,setItems]=useState<Tournament[]>([]),[selected,setSelected]=useState(''),[status,setStatus]=useState('Cargando torneos…');
 const [accessRefresh,setAccessRefresh]=useState(0);
 const [logoData,setLogoData]=useState<{tid:string;logos:Logos}>({tid:'',logos:{}});const [accessData,setAccessData]=useState<{tid:string;access:ReportAccess|null}>({tid:'',access:null});
 const logos=logoData.tid===selected?logoData.logos:{};const access=accessData.tid===selected?accessData.access:null;
 async function reloadResults(){setAccessRefresh(v=>v+1);try{const r=await fetch('/api/relampagos',{cache:'no-store'});if(r.ok){const d=await r.json();if(Array.isArray(d.tournaments))setItems(d.tournaments)}}catch{/* next automatic refresh retries */}}
 useEffect(()=>{if(!selected)return;let alive=true;const tid=selected;async function loadLogos(){try{const r=await fetch(`/api/relampagos/${encodeURIComponent(tid)}/escudos`,{cache:'no-store'});if(r.ok){const d=await r.json();if(alive&&d.teams)setLogoData({tid,logos:d.teams})}}catch{/* keep last known logo */}}async function loadAccess(){try{const r=await fetch(`/api/relampagos/${encodeURIComponent(tid)}/report-access`,{credentials:'same-origin',cache:'no-store'});if(r.ok){const d=await r.json();if(alive&&Array.isArray(d.allowed))setAccessData({tid,access:d})}}catch{/* public match link remains available */}}loadLogos();loadAccess();const badgeTimer=setInterval(loadLogos,60000),accessTimer=setInterval(loadAccess,15000);return()=>{alive=false;clearInterval(badgeTimer);clearInterval(accessTimer)}},[selected,isAdmin,accessRefresh]);
 useEffect(()=>{let alive=true;async function refresh(){try{const r=await fetch('/api/relampagos',{cache:'no-store'});if(!r.ok)throw Error();const d=await r.json();if(!Array.isArray(d.tournaments))throw Error();if(alive){setItems(d.tournaments);setStatus('')}}catch{if(alive)setStatus('No se pudo actualizar el torneo. Inténtalo de nuevo.')}}refresh();const timer=setInterval(refresh,5000);window.addEventListener("focus",refresh);window.addEventListener("pageshow",refresh);return()=>{alive=false;clearInterval(timer);window.removeEventListener("focus",refresh);window.removeEventListener("pageshow",refresh)}},[]);
 const t=items.find(x=>x.id===selected);
 const adminUrl=location.hostname.endsWith('pages.dev')?'https://p01--los-intocables-fc--rms4yk6fyczc.code.run/admin':'/admin/relampagos';
 return <section className="li-lightning"><style>{bracketStyle}</style><style>{groupStyle}</style><style>{`
 .li-lightning .lt-fixture{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;padding:18px 12px;margin:10px 0;background:linear-gradient(120deg,#242730,#101217);border:1px solid #bca06455;border-radius:12px;text-decoration:none;color:#fff;text-align:center;transition:border-color .2s,transform .2s}.li-lightning .lt-fixture:hover{border-color:#e4bd70;transform:translateY(-2px)}.lt-fixture strong{overflow-wrap:anywhere}.lt-fixture b{background:#e4bd70;color:#15110a;padding:10px 15px;border-radius:8px}.lt-fixture small{display:block;color:#a7a7ae;margin-top:5px;font-size:10px}
 .li-lightning .lt-fixture-card{position:relative;margin:10px 0;min-width:0;background:#111d30;border:1px solid #bca06455;border-radius:12px;overflow:hidden}.li-lightning .lt-fixture-card:hover{border-color:#e4bd70}.li-lightning .lt-fixture-card .lt-fixture{margin:0;border:0;border-radius:0;background:linear-gradient(120deg,#1c3559,#101a2d);min-height:100px;padding:14px 8px;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:8px;transition:background .2s}.li-lightning .lt-fixture-card.has-sync .lt-fixture{padding-top:35px}.li-lightning .lt-fixture-card .lt-fixture:hover{transform:none;background:linear-gradient(120deg,#23446e,#172840)}.li-lightning .lt-sync-button{position:absolute;z-index:2;right:7px;top:7px;max-width:calc(100% - 14px);border:1px solid #d5b36c80!important;border-radius:5px!important;background:#222f42!important;color:#ffe0a2!important;padding:5px 9px!important;font:800 10px/1.1 system-ui,sans-serif!important;box-shadow:none!important;text-transform:none!important;letter-spacing:0!important;cursor:pointer}.li-lightning .lt-sync-button:hover{background:#e8c479!important;color:#14110b!important}.li-lightning .lt-sync-button:disabled{opacity:.6;cursor:wait}.li-lightning .lt-result{display:flex;flex-direction:column;align-items:center;min-width:0;gap:3px}.li-lightning .lt-fixture-card .lt-result b{display:block;font-variant-numeric:tabular-nums;white-space:nowrap;font-size:clamp(16px,2vw,22px);border-radius:8px}.li-lightning .lt-fixture-card .lt-result small{margin:0;font-size:10px}.li-lightning .lt-ea-ok{color:#8ce8a4!important}.li-lightning .lt-team-identity{display:flex;flex-direction:column;align-items:center;gap:5px;line-height:1.15;min-width:0;overflow-wrap:anywhere}.li-lightning .lt-team-identity.compact{display:inline-flex;flex-direction:row;align-items:center;gap:6px;max-width:100%;vertical-align:middle}.li-lightning .lt-crest{display:inline-block;width:36px;height:36px;flex-shrink:0;object-fit:contain;vertical-align:middle;filter:drop-shadow(0 2px 4px #0006)}.li-lightning .lt-crest.compact{width:20px;height:20px;filter:none}.li-lightning .lt-crest-fallback{display:inline-flex;justify-content:center;align-items:center;border:1px solid #ffffff25;border-radius:50%;background:#ffffff08;color:#aab8ca;font-size:11px;font-weight:800;letter-spacing:0;filter:none}.li-lightning .lt-crest-fallback.compact{font-size:8px}.li-lightning .lt-sync-feedback{padding:9px 10px;background:#302819;color:#ffe5ae;font:12px/1.45 system-ui,sans-serif;text-align:left;overflow-wrap:anywhere}.li-lightning .lt-sync-feedback.ok{background:#153126;color:#9be5ae}.li-lightning .lt-sync-feedback a{display:block;color:inherit;text-decoration:underline;margin-top:5px;font-weight:700}.li-lightning .lt-team-identity span{min-width:0;overflow-wrap:anywhere}.li-lightning .lt-participant{display:flex;align-items:center;gap:7px}.li-lightning .lt-round .lt-fixture-card .lt-fixture{grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);padding-left:4px;padding-right:4px;font-size:11px}.li-lightning .lt-round .lt-fixture-card .lt-result b{font-size:14px;padding:5px}.li-lightning .lt-round .lt-crest{width:28px;height:28px}.li-lightning .lt-round .lt-fixture-card .lt-result small{font-size:8px}.li-lightning .lt-round .lt-team-identity{font-size:11px}@media(max-width:480px){.li-lightning .lt-fixture-card .lt-fixture{gap:5px;padding:10px 5px;font-size:11px}.li-lightning .lt-fixture-card.has-sync .lt-fixture{padding-top:32px}.li-lightning .lt-crest{width:31px;height:31px}.li-lightning .lt-fixture-card .lt-result b{padding:7px;font-size:16px}.li-lightning .lt-crest.compact{width:16px;height:16px}}
 .li-lightning{--gold:#e4bd70;color:#f5f2eb}.li-lightning .lt-hero{padding:clamp(20px,5vw,48px);background:radial-gradient(ellipse at 90% 0%,#6e562b80,transparent 58%),linear-gradient(145deg,#17191e,#0c0d10);border:1px solid #ad8b494f;border-radius:18px;margin-bottom:20px}.li-lightning .lt-kicker{color:var(--gold);font-size:11px;font-weight:900;letter-spacing:3px}.li-lightning h2{font:900 clamp(32px,6vw,65px) 'Barlow Condensed',sans-serif;line-height:1;margin:12px 0;color:#fff}.li-lightning .lt-meta{display:flex;flex-wrap:wrap;gap:10px;margin:20px 0}.li-lightning .lt-meta span{background:#ffffff0b;border:1px solid #ffffff20;border-radius:8px;padding:10px 14px;font-size:12px}.li-lightning .lt-admin{display:inline-block;background:var(--gold);color:#15110a;padding:12px 18px;font-weight:800;border-radius:7px}.li-lightning select{background:#18191e;color:#fff;border:1px solid #ffffff30;padding:12px;border-radius:8px;max-width:100%;margin-bottom:20px}.li-lightning .lt-grid{display:flex;overflow-x:auto;gap:14px;padding:8px 0 20px;align-items:flex-start}.li-lightning .lt-round{flex:0 0 220px;min-width:0}.li-lightning .lt-round h3{color:var(--gold);font-size:12px;text-transform:uppercase;letter-spacing:1px}.li-lightning .lt-match{background:#17191e;border:1px solid #ffffff20;border-radius:9px;margin:10px 0;padding:10px}.li-lightning .lt-match small{color:#a7a7ae;font-size:10px}.li-lightning .lt-team{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:9px 0;font-size:13px;overflow-wrap:anywhere}.li-lightning .lt-team+.lt-team{border-top:1px solid #ffffff15}.li-lightning .lt-win{color:var(--gold);font-weight:800}.li-lightning .lt-teams{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:7px}.li-lightning .lt-teams div{background:#18191e;border:1px solid #ffffff15;border-radius:7px;padding:10px;font-size:12px;overflow-wrap:anywhere}.li-lightning .lt-teams b{color:var(--gold);margin-right:8px}.li-lightning .lt-champion{color:var(--gold);font-size:21px;font-weight:800;margin:18px 0}
 `}</style><div className="lt-hero"><div className="lt-kicker">LOS INTOCABLES FC / COMPETICIÓN</div><h2>{t?.name||'TORNEOS RELÁMPAGO'}</h2><p>Cuadro oficial, resultados y participantes. Actualización cada 5 segundos.</p>{t&&<div className="lt-meta"><span>{t.date} · {t.start} h</span><span>{t.teams.length} equipos</span>{t.format==='groups_double'&&<span>Grupos Doble</span>}<span>Cierre: {t.close} h</span></div>}<a className="lt-admin" style={{marginRight:8}} href="https://p01--los-intocables-fc--rms4yk6fyczc.code.run/perfil">Área de capitanes ↗</a>{(isAdmin||location.hostname.endsWith('pages.dev'))&&<a className="lt-admin" href={adminUrl}>Panel de organización ↗</a>}</div>{status&&<p role="status">{status}</p>}{t?<div style={{display:"flex",flexWrap:"wrap",gap:10}}><button className="lt-admin" onClick={()=>setSelected('')}>← Todos los relámpagos</button>{(isAdmin||access?.admin)&&<a className="lt-admin" href={backend+"/admin/relampagos/"+encodeURIComponent(t.id)+"/copia.png"}>Generar foto</a>}</div>:<div className="lt-teams">{items.map(x=><button key={x.id} onClick={()=>setSelected(x.id)} style={{background:'#17191e',color:'#fff',border:'2px solid '+(x.tier==='Bronze'?'#b77b50':x.tier==='Silver'?'#a9b6c7':'#d9ad42'),borderRadius:12,padding:20,textAlign:'left',cursor:'pointer'}}><strong style={{display:'block',fontSize:22,color:x.tier==='Bronze'?'#b77b50':x.tier==='Silver'?'#a9b6c7':'#d9ad42'}}>⚡ {x.name}</strong><small>{x.teams.length} equipos · {x.date} · {x.start}</small></button>)}</div>}{!items.length&&!status&&<p>No hay torneos publicados todavía.</p>}{t&&<>{t.league&&t.groups?.length?<GroupStage t={t} logos={logos} access={access} onSync={reloadResults}/>:t.league&&<><Teletext tournament={t} logos={logos}/><h3>Fase de liga</h3>{t.league.map((day,r)=><details key={r} className="lt-match"><summary>Jornada {r+1} · {day.filter(m=>m.score!==null).length}/{day.length} partidos</summary>{day.map((m,i)=><FixtureCard key={i} t={t} m={m} cup={-1} r={r} i={i} logos={logos} access={access} onSync={reloadResults}/>)}</details>)}</>}{(t.cups|| (t.rounds?[{name:'Eliminatorias',rounds:t.rounds}]:[])).map((cup,ci)=><KnockoutBracket key={cup.name} t={t} name={cup.name} rounds={cup.rounds} cup={ci} logos={logos} access={access} onSync={reloadResults}/>)}{t.league&&!t.groups?.length&&!t.cups?.length&&<p>El cuadro de las copas se generará al terminar las tres jornadas.</p>}<h3>Equipos inscritos · {t.teams.length}</h3><div className="lt-teams">{t.teams.map((team,i)=><div key={team} className="lt-participant"><b>{String(i+1).padStart(2,'0')}</b><TeamName team={team} logos={logos} compact/></div>)}</div></>}</section>
}

function Teletext({tournament:t,logos}:{tournament:Tournament;logos:Logos}){
 const [clock,setClock]=useState(new Date());
 const [focus,setFocus]=useState('');
 const [page,setPage]=useState(0);
 useEffect(()=>{const id=setInterval(()=>setClock(new Date()),1000);return()=>clearInterval(id)},[]);
 useEffect(()=>{setPage(0);setFocus('')},[t.id]);
 const rows=t.standings||[],pageSize=20,pages=Math.max(1,Math.ceil(rows.length/pageSize)),current=Math.min(page,pages-1);
 const cups=['CHAMPIONS','EUROPA','CONFERENCE'];
 const group=(i:number)=>(t.sizes||[]).findIndex((_,j)=>i<(t.sizes||[]).slice(0,j+1).reduce((a,b)=>a+b,0));
 return <section className="lt-teletext" aria-label="Clasificación estilo teletexto"><style>{`
 .li-lightning .lt-teletext{max-width:920px;margin:24px auto 32px;padding:clamp(10px,3vw,26px);background:#030303;color:#fff;border:1px solid #303030;font-family:"Courier New",monospace;font-weight:700;font-size:clamp(11px,2.1vw,17px);letter-spacing:.045em;font-variant-numeric:tabular-nums;line-height:1.35;box-shadow:0 10px 40px #0008}
 .lt-teletext .tt-top,.lt-teletext .tt-head,.lt-teletext .tt-nav,.lt-teletext .tt-legend{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
 .lt-teletext .tt-top{font-size:.77em;color:#fff}.lt-teletext .tt-page{color:#5ffaff}.lt-teletext .tt-brand{background:#087aca;color:#fff;padding:0 12px;letter-spacing:.15em}
 .lt-teletext .tt-head{margin:8px 0;border-bottom:1px dashed #52eaff;padding-bottom:7px}.lt-teletext .tt-head strong{font-family:"Courier New",monospace;font-size:clamp(28px,6vw,57px);font-weight:1000;letter-spacing:-.08em;color:#fffb00;line-height:1}.lt-teletext .tt-head span{color:#55ff32;text-align:right;font-size:.8em}
 .lt-teletext .tt-strip{background:#fffa00;color:#000;text-align:center;letter-spacing:.26em;padding:3px 4px;margin:7px 0 3px;font-size:.9em}
 .lt-teletext .tt-row{display:grid;grid-template-columns:2.1em minmax(0,1fr) 2.5em 2em 3.2em;align-items:center;gap:.45em;padding:2px 3px;text-align:right;border:0;background:transparent;color:#fff;font:inherit;letter-spacing:inherit;width:100%;border-radius:0;box-shadow:none}
 .lt-teletext button.tt-row{cursor:pointer}.lt-teletext .tt-row .tt-team{text-align:left;overflow-wrap:anywhere;line-height:1.22}.lt-teletext .tt-pos{color:#65ff47}.lt-teletext .tt-pts{color:#fffc00}.lt-teletext .tt-pj{color:#53f8ff}.lt-teletext .tt-dg{color:#fe4848}.lt-teletext .tt-dg.pos{color:#62ff48}.lt-teletext .tt-dg.zero{color:#aaa}
 .lt-teletext .tt-row.selected-team,.lt-teletext button.tt-row:hover{background:#58eb00!important;color:#000!important}.lt-teletext .tt-row.selected-team span,.lt-teletext button.tt-row:hover span{color:#000!important}
 .lt-teletext .tt-cup{display:inline-block;width:.62em;height:.62em;margin-right:.55em;background:#20bcff;vertical-align:middle}.lt-teletext .tt-cup.c1{background:#ff9b24}.lt-teletext .tt-cup.c2{background:#6bff43}.lt-teletext .tt-cup.c-1{background:#777}
 .lt-teletext .tt-legend{font-size:.68em;margin:12px 0;color:#ddd}.lt-teletext .tt-nav{border-top:1px dashed #53f8ff;padding:8px 0;margin-top:8px;font-size:.8em}.lt-teletext .tt-nav button{background:#030303!important;color:#53f8ff!important;border:1px solid #53f8ff;border-radius:0;font:inherit;padding:5px 8px;box-shadow:none}.lt-teletext .tt-nav button:disabled{opacity:.35;cursor:default}
 .lt-teletext .tt-bottom{background:#1737dc;color:#fff;text-align:center;font-size:.72em;letter-spacing:.12em;padding:4px;line-height:1.4}
 @media(max-width:480px){.lt-teletext .tt-row{grid-template-columns:1.6em minmax(0,1fr) 2.2em 1.5em 2.7em;gap:.3em;padding:3px 1px}.lt-teletext .tt-brand{padding:0 4px}.lt-teletext .tt-head span{font-size:.68em}}
 `}</style><div className="tt-top"><span className="tt-page">PÁG.302</span><span className="tt-brand">TELETEXTO</span><time>{clock.toLocaleTimeString('es-ES',{timeZone:'Europe/Madrid'})}</time></div><div className="tt-head"><strong>FÚTBOL</strong><span>LOS INTOCABLES FC<br/>RELÁMPAGO · 3 JORNADAS</span></div><div className="tt-strip">CLASIFICACIÓN</div><div className="tt-row" aria-hidden="true"><span></span><span className="tt-team"></span><span className="tt-pts">PTS</span><span className="tt-pj">J</span><span className="tt-dg">DIF</span></div>{rows.slice(current*pageSize,(current+1)*pageSize).map((x,j)=>{const i=current*pageSize+j,k=group(i);return <button type="button" className={'tt-row '+(focus===x.team?'selected-team':'')} key={x.team} onClick={()=>setFocus(focus===x.team?'':x.team)} aria-pressed={focus===x.team} aria-label={(i+1)+' '+x.team+', '+x.pts+' puntos, '+x.pj+' partidos, diferencia '+x.dg+', '+(cups[k]||'Sin destino')}><span className="tt-pos">{i+1}</span><span className="tt-team"><i className={'tt-cup c'+k}/><TeamName team={x.team} logos={logos} compact/></span><span className="tt-pts">{x.pts}</span><span className="tt-pj">{x.pj}</span><span className={'tt-dg '+(x.dg>0?'pos':x.dg===0?'zero':'')}>{x.dg>0?'+':''}{x.dg}</span></button>})}{!rows.length&&<p>No hay clasificación disponible.</p>}<div className="tt-legend">{cups.slice(0,t.sizes?.length||0).map((c,i)=><span key={c}><i className={'tt-cup c'+i}/>{c}</span>)}</div><div className="tt-nav"><button disabled={current===0} onClick={()=>setPage(current-1)}>◀ ANTERIOR</button><span>{current+1}/{pages} · {rows.length} EQUIPOS</span><button disabled={current+1>=pages} onClick={()=>setPage(current+1)}>SIGUIENTE ▶</button></div><div className="tt-bottom">CLASIFICACIÓN · CONSULTA AUTOMÁTICA CADA 5 S</div></section>
}

function GroupTeletext({t,logos}:{t:Tournament;logos:Logos}){
 const [clock,setClock]=useState(new Date());
 useEffect(()=>{const timer=setInterval(()=>setClock(new Date()),1000);return()=>clearInterval(timer)},[]);
 const finished=Boolean(t.league?.length)&&t.league!.every(day=>day.every(m=>m.score!==null));
 return <section className="lt-group-teletext" aria-label="Clasificación de grupos estilo teletexto">
 <style>{`
 .li-lightning .lt-group-teletext{box-sizing:border-box;min-width:0;width:100%;max-width:1080px;margin:24px auto 28px;padding:clamp(10px,2.4vw,25px);background:#000;color:#fff;border:2px solid #23dce5;box-shadow:0 12px 30px #000b;font:700 clamp(13px,1.56vw,19px)/1.35 "Courier New",monospace;font-variant-numeric:tabular-nums;letter-spacing:0}
 .lt-group-teletext *{box-sizing:border-box}
 .app:has(.lt-group-teletext) .x-news{position:relative;inset:auto;margin:16px 14px}
 .lt-group-teletext .gtt-top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:.8em;color:#fff}
 .lt-group-teletext .gtt-brand{background:#101ddd;color:#fff;padding:1px 9px;letter-spacing:.1em}
 .lt-group-teletext .gtt-page,.lt-group-teletext .gtt-clock{color:#44f4ff}
 .lt-group-teletext .gtt-title{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:12px 0 15px;padding-bottom:10px;border-bottom:2px solid #29e6f4}
 .lt-group-teletext .gtt-title strong{font:900 clamp(28px,5vw,56px)/.95 "Courier New",monospace;color:#fffb00;letter-spacing:-.07em}
 .lt-group-teletext .gtt-title span{color:#3ffb48;font-size:.8em;text-align:right}
 .lt-group-teletext .gtt-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:clamp(14px,2.7vw,32px);align-items:start}
 .lt-group-teletext .gtt-panel{min-width:0}
 .lt-group-teletext .gtt-group{background:#fffa00;color:#000;font:inherit;letter-spacing:.15em;text-align:center;padding:5px 2px;margin:0 0 8px}
 .li-lightning .lt-group-teletext table{display:table;width:100%;min-width:0;max-width:100%;border:0;border-collapse:collapse;table-layout:fixed;margin:0;background:#000;font:inherit;color:#fff}
 .li-lightning .lt-group-teletext th,.li-lightning .lt-group-teletext td{border:0;background:transparent;min-width:0;padding:7px 3px;text-align:right;font:inherit;line-height:1.2;white-space:nowrap;vertical-align:middle}
 .li-lightning .lt-group-teletext thead th{padding-top:2px;padding-bottom:6px;border-bottom:1px dashed #23dce5;color:#44f4ff;font-size:.83em}
 .li-lightning .lt-group-teletext th:nth-child(2),.li-lightning .lt-group-teletext td:nth-child(2){text-align:left;white-space:normal;overflow-wrap:anywhere}
 .lt-group-teletext col.gtt-pos{width:4ch}.lt-group-teletext col.gtt-played{width:3ch}.lt-group-teletext col.gtt-diff{width:4ch}.lt-group-teletext col.gtt-points{width:4ch}
 .lt-group-teletext .gtt-team-qualified{color:#52ff52}.lt-group-teletext .gtt-team-europa{color:#ffb347}.lt-group-teletext .gtt-team-out{color:#ff5555}.lt-group-teletext .gtt-team-pending{color:#fff}
 .li-lightning .lt-group-teletext td.gtt-pj{color:#44f4ff}.li-lightning .lt-group-teletext td.gtt-pts,.li-lightning .lt-group-teletext th.gtt-pts{color:#fffb00}
 .li-lightning .lt-group-teletext td.gtt-plus{color:#52ff52}.li-lightning .lt-group-teletext td.gtt-minus{color:#ff5555}
 .lt-group-teletext .gtt-key{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px 18px;font-size:.76em;margin:15px 0 11px}
 .lt-group-teletext .gtt-bottom{background:#101ddd;color:#fff;margin-top:8px;padding:6px 4px;text-align:center;font-size:.75em}
 @media(max-width:480px){.li-lightning .lt-group-teletext{font-size:13px;padding:9px}.lt-group-teletext .gtt-title{margin:10px 0}.lt-group-teletext .gtt-title span{text-align:left}.lt-group-teletext .gtt-grid{gap:16px}.li-lightning .lt-group-teletext th,.li-lightning .lt-group-teletext td{padding:7px 2px}}
 `}</style>
 <div className="gtt-top"><span className="gtt-page">PÁG. 302</span><span className="gtt-brand">TELETEXTO</span><time className="gtt-clock">{clock.toLocaleTimeString('es-ES',{timeZone:'Europe/Madrid'})}</time></div>
 <div className="gtt-title"><strong>CLASIFICACIÓN</strong><span>LOS INTOCABLES FC<br/>RELÁMPAGOS · {finished?'FASE FINALIZADA':'FASE DE GRUPOS'}</span></div>
 <div className="gtt-grid">{t.groups!.map((_,gi)=>{const label='GRUPO '+String.fromCharCode(65+gi);const rows=t.group_standings?.[gi]||[];return <section key={gi} className="gtt-panel" aria-label={label}>
 <h3 className="gtt-group">{label}</h3>
 {rows.length?<table aria-label={'Clasificación '+label}><colgroup><col className="gtt-pos"/><col/><col className="gtt-played"/><col className="gtt-diff"/><col className="gtt-points"/></colgroup><thead><tr><th scope="col">POS</th><th scope="col">EQUIPO</th><th scope="col">PJ</th><th scope="col">DG</th><th scope="col" className="gtt-pts">PTS</th></tr></thead><tbody>
 {rows.map((x,i)=><tr key={x.team} className={destination(t,gi,i)===0?'gtt-team-qualified':destination(t,gi,i)===1?'gtt-team-europa':finished?'gtt-team-out':'gtt-team-pending'}><td>{String(i+1).padStart(2,'0')}</td><td><TeamName team={x.team} logos={logos} compact/></td><td className="gtt-pj">{x.pj}</td><td className={x.dg>0?'gtt-plus':x.dg<0?'gtt-minus':''}>{x.dg>0?'+':''}{x.dg}</td><td className="gtt-pts">{x.pts}</td></tr>)}
 </tbody></table>:<p>Clasificación no disponible.</p>}
 </section>})}</div>
 <div className="gtt-key">{planFor(t).map((plan,i)=><span key={plan.name} className={i===0?'gtt-team-qualified':'gtt-team-europa'}>■ {plan.name.startsWith('GRUPOS')?'SEMIFINALISTAS':plan.name.toUpperCase()}</span>)}<span className={finished?'gtt-team-out':'gtt-team-pending'}>■ {finished?'ELIMINADOS':'FUERA DE SEMIFINALES'}</span></div>
 <div className="gtt-bottom">CLASIFICACIÓN AUTOMÁTICA · ACTUALIZACIÓN CADA 5 S</div>
 </section>
}

function GroupStage({t,logos,access,onSync}:{t:Tournament;logos:Logos;access:ReportAccess|null;onSync:()=>void}){
 return <><GroupTeletext t={t} logos={logos}/><section className="lt-schedule"><header className="lt-schedule-heading"><h2>Fase de grupos</h2><span>Calendario y resultados</span></header><div className="lt-schedule-grid">{t.groups!.map((members,gi)=>{
 const days=(t.league||[]).map(day=>day.map((m,i)=>({m,i})).filter(({m})=>members.includes(m.a||'')&&members.includes(m.b||'')));
 const all=days.flat(),done=all.filter(({m})=>m.score!==null).length;
 return <section className={`lt-schedule-group group-${gi%2?'b':'a'}`} key={gi}><header className="lt-schedule-group-header"><div><span className="lt-group-heading">GRUPO</span><strong>{String.fromCharCode(65+gi)}</strong></div><div className="lt-group-progress"><span>{done} / {all.length} partidos</span><div><i style={{width:all.length?100*done/all.length+'%':'0%'}}/></div></div></header>{days.map((matches,r)=><details open key={r} className="lt-schedule-day"><summary><span className="lt-day-number">{String(r+1).padStart(2,'0')}</span><strong>Jornada {r+1}</strong><small>{matches.filter(({m})=>m.score!==null).length}/{matches.length}</small></summary>{matches.map(({m,i})=><FixtureCard key={i} t={t} m={m} cup={-1} r={r} i={i} logos={logos} access={access} onSync={onSync} schedule/>)}</details>)}</section>})}</div></section>{!t.cups?.length&&planFor(t).map((plan,i)=><KnockoutBracket key={plan.name} t={t} name={plan.name} cup={i} rounds={previewFor(plan)} logos={{}} access={null} onSync={onSync} placeholder/>)}</>
}

