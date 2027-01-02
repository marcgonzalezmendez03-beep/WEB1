import {useCallback,useEffect,useRef,useState} from 'react';
import {Clock3,Users,Shield,Check,Plus,Download,Play,Pause,RefreshCw,Radio,Twitch,ExternalLink,ArrowLeft,ArrowRight,Lock,Settings2,ListChecks,Flag} from 'lucide-react';
import arenaStyle from './draftV2.css?inline';
import {DraftCountdown} from './DraftCountdown';

export const roles=['POR','DFC','MC','LAT','DC'] as const;
export type Role=typeof roles[number];
const roleNames:Record<Role,string>={POR:'Portero',DFC:'Defensa',MC:'Medio',LAT:'Carrilero',DC:'Delantero'};
const canon=(x:string):Role|undefined=>({GK:'POR',POR:'POR',DFC:'DFC',CB:'DFC',MC:'MC',MCD:'MC',MCO:'MC',LAT:'LAT',LI:'LAT',LD:'LAT',DC:'DC',EXT:'DC',EI:'DC',ED:'DC'} as Record<string,Role>)[x];
export type Player={id:string;name:string;positions:string[];elo?:number;approved?:boolean;source?:string};
type Team={name:string;players:Player[];captain?:string;captainPlayerId?:string;lineup?:string[]};
type History={edition:number;title:string;winner:string;teams:Team[];scores?:string};
type Draft={version:number;edition:number;title:string;status:'open'|'closed'|'live'|'paused'|'ready';size:number;seconds:number;offerSize:number;teams:Team[];players:Player[];picks:(Player&{team:string;pick:number})[];draftOrder?:number[];deadline:number|null;remaining?:number;offerIds?:string[];offerFallback?:boolean;autoPick?:boolean;approvalRequired?:boolean;scheduledAt?:string;events:{time:number;msg:string}[];history:History[];rankings:(Player&{wins:number;titles:number})[]};
export type Identity={role:string;name?:string;captainTeam?:number|null;adultConfirmed?:boolean;chatName?:string;twitchLogin?:string;requestedEa?:string;linkedEa?:string;linkStatus?:string;entry?:{id:string;positions:string[];team?:string;approved:boolean}};
export async function api<T>(url:string,body?:Record<string,unknown>):Promise<T>{const r=await fetch(url,{credentials:'same-origin',cache:'no-store',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});const j=await r.json();if(!r.ok)throw Error(j.error||'No se pudo completar la operación');return j as T}
const names:Record<Draft['status'],string>={open:'Inscripción abierta',closed:'Inscripción cerrada',live:'Draft en directo',paused:'Pausado',ready:'Equipos completos'};
const slots:{code:string;role:Role;x:number;y:number}[]=[{code:'POR',role:'POR',x:50,y:89},{code:'DFC I',role:'DFC',x:23,y:71},{code:'DFC C',role:'DFC',x:50,y:71},{code:'DFC D',role:'DFC',x:77,y:71},{code:'CAI',role:'LAT',x:13,y:43},{code:'MCD',role:'MC',x:50,y:52},{code:'CAD',role:'LAT',x:87,y:43},{code:'MC I',role:'MC',x:34,y:32},{code:'MC D',role:'MC',x:66,y:32},{code:'DC I',role:'DC',x:33,y:13},{code:'DC D',role:'DC',x:67,y:13}];
const fits=(p:Player,r:Role)=>canon(p.positions[0])===r?2:p.positions.slice(1).some(x=>canon(x)===r)?1:0;
// Exact dynamic programming: first minimize outside-position assignments,
// then maximize first choices. Never change the player's registered preferences.
function lineup(t:Team){
 if(t.lineup?.length===11&&t.players.length===11&&new Set(t.lineup).size===11&&t.lineup.every(id=>t.players.some(p=>p.id===id)))return slots.map((slot,i)=>({slot,player:t.players.find(p=>p.id===t.lineup![i])}));
 let dp=new Map<number,{score:number;inds:number[]}>([[0,{score:0,inds:[]}]]);
 for(const p of t.players.slice(0,11)){const next=new Map<number,{score:number;inds:number[]}>();for(const [mask,record] of dp)for(let i=0;i<11;i++){if(mask&(1<<i))continue;const fit=fits(p,slots[i].role),score=record.score+(fit?1000+fit*10:0)+(fit&&slots[i].role==='POR'?1:0),key=mask|(1<<i);if(!next.has(key)||next.get(key)!.score<score)next.set(key,{score,inds:[...record.inds,i]})}dp=next}
 const best=[...dp.values()].sort((a,b)=>b.score-a.score)[0]?.inds||[];
 return slots.map((slot,i)=>({slot,player:t.players[best.indexOf(i)] as Player|undefined}));
}
function saveLineups(teams:Team[],title:string){const w=1200,h=640*Math.ceil(teams.length/2)+100,c=document.createElement('canvas');c.width=w;c.height=h;const ctx=c.getContext('2d');if(!ctx)return;ctx.fillStyle='#101e30';ctx.fillRect(0,0,w,h);ctx.fillStyle='#d9f9a4';ctx.font='bold 34px Arial';ctx.textAlign='center';ctx.fillText(title,w/2,58,1150);teams.forEach((t,i)=>{const x=(i%2)*600+20,y=Math.floor(i/2)*640+90;ctx.fillStyle='#153e38';ctx.fillRect(x,y,560,610);ctx.strokeStyle='#b9e6d090';ctx.lineWidth=2;ctx.strokeRect(x+15,y+50,530,545);ctx.beginPath();ctx.moveTo(x+15,y+322);ctx.lineTo(x+545,y+322);ctx.stroke();ctx.beginPath();ctx.arc(x+280,y+322,57,0,Math.PI*2);ctx.stroke();ctx.fillStyle='#fff';ctx.font='bold 28px Arial';ctx.fillText(t.name,x+280,y+34,535);lineup(t).forEach(({slot,player})=>{const px=x+15+slot.x*5.3,py=y+50+slot.y*5.45;ctx.fillStyle=player&&fits(player,slot.role)===0?'#a95b2e':'#14303c';ctx.fillRect(px-61,py-18,122,42);ctx.fillStyle='#c9ed97';ctx.font='bold 12px Arial';ctx.fillText(slot.code,px,py-2);ctx.fillStyle='#fff';ctx.font='bold 14px Arial';ctx.fillText(player?.name||'—',px,py+16,116)})});const a=document.createElement('a');a.download='draft-onces.png';a.href=c.toDataURL('image/png');a.click()}
function PositionFields({first='MC',second=''}:{first?:string;second?:string}){return <div className="dv-fields"><label>Primera posición<select name="first" key={first} defaultValue={first}>{roles.map(r=><option key={r} value={r}>{roleNames[r]}</option>)}</select></label><label>Segunda posición<select name="second" key={second} defaultValue={second}><option value="">Ninguna</option>{roles.map(r=><option key={r} value={r}>{roleNames[r]}</option>)}</select></label></div>}
function fromPositions(f:FormData){return [...new Set([String(f.get('first')||''),String(f.get('second')||'')].filter(Boolean))]}
function Pitch({team}:{team:Team}){const assignments=lineup(team);return <div className="dv-pitch-card"><div className="dv-pitch-head"><strong>{team.name}</strong><span>3-5-2 · {team.players.length}/11</span></div><div className="dv-pitch"><div className="dv-half"/><div className="dv-circle"/><div className="dv-box dv-box-top"/><div className="dv-box dv-box-bottom"/>{assignments.map(({slot,player})=><div key={slot.code} className={'dv-pitch-player'+(player?' filled':'')+(player&&!fits(player,slot.role)?' out':'')} style={{left:slot.x+'%',top:slot.y+'%'}} title={player?player.name+' · '+player.positions.join('/'):'Vacante'}><span>{slot.code}</span><b>{player?.name||'—'}</b></div>)}</div>{team.players.length===11&&assignments.some(({slot,player})=>player&&!fits(player,slot.role))&&<small className="dv-warning">Naranja: posición de emergencia.</small>}</div>}
function PositionList({s}:{s:Draft}){const selected=new Set(s.teams.flatMap(t=>t.players.map(p=>p.id)));return <div className="dv-positions">{roles.map(r=>{const players=s.players.filter(p=>canon(p.positions[0])===r);return <div key={r} className="dv-position"><div className="dv-pos-head"><span className={'dv-role '+r}>{r}</span><b>{roleNames[r]}</b><strong>{players.length}</strong></div><div className="dv-pos-list">{players.length?players.map(p=><div className={'dv-person'+(selected.has(p.id)?' picked':'')} key={p.id}><span>{p.name}</span>{selected.has(p.id)?<Check size={14}/>:p.positions[1]?<small>{p.positions[1]}</small>:p.approved===false?<small>Pend.</small>:null}</div>):<p>Sin inscritos</p>}</div></div>})}</div>}
function Activity({s}:{s:Draft}){return <div className="dv-panel"><h3>Actividad reciente</h3><div className="dv-events">{s.events.slice(0,9).map((e,i)=><div key={e.time+':'+i}><time>{new Date(e.time).toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit'})}</time><b>{e.msg.includes(" ficha a ")?<>{e.msg.split(" ficha a ")[0]} ficha a <strong className="dv-activity-name">{e.msg.split(" ficha a ")[1].split(" · ")[0]}</strong>{e.msg.includes(" · ")?" · "+e.msg.split(" · ").slice(1).join(" · "):""}</>:e.msg}</b></div>)}{!s.events.length&&<p>No hay actividad.</p>}</div></div>}
const nextTurn=(s:Draft)=>s.draftOrder?.[s.picks.length]??(Math.floor(s.picks.length/s.teams.length)%2?s.teams.length-1-s.picks.length%s.teams.length:s.picks.length%s.teams.length);
type Act=(type:string,data?:Record<string,unknown>)=>Promise<boolean>;
function Picks({s,canPick,act,busy}:{s:Draft;canPick:boolean;act:Act;busy:boolean}){const [now,setNow]=useState(Date.now());useEffect(()=>{const t=setInterval(()=>setNow(Date.now()),250);return()=>clearInterval(t)},[]);const idx=nextTurn(s),t=s.teams[idx],cards=(s.offerIds||[]).map(id=>s.players.find(p=>p.id===id)).filter((p):p is Player=>!!p);const remaining=s.status==='paused'?Math.ceil((s.remaining||0)/1000):Math.max(0,Math.ceil(((s.deadline||now)-now)/1000));const total=s.draftOrder?.length??s.teams.length*11;return <div className="dv-panel dv-live"><div className="dv-live-top"><div><span className="dv-eyebrow">Turno {s.picks.length+1} de {total}</span><h2>{t?.name||'Draft'}</h2><p>{t?.captain?'Capitán: '+t.captain:'Selección por administración'}</p></div><div className={'dv-clock'+(remaining<=5?' urgent':'')}><Clock3 size={20}/><b>{String(remaining).padStart(2,'0')}</b><small>seg</small></div></div><div className="dv-progress"><i style={{width:100*Math.min(1,s.picks.length/Math.max(1,total))+'%'}}/></div>{s.offerFallback?<p className="dv-warning">No queda ningún jugador compatible con las plazas disponibles de este equipo. Selección de emergencia.</p>:<p className="dv-hint"><Shield size={15}/> Cartas filtradas por necesidades del equipo y posiciones registradas.</p>}<div className="dv-cards">{cards.map(p=><div key={p.id} className="dv-card"><div className="dv-card-top"><b>{p.elo||1000}<small>ELO</small></b><span className={'dv-role '+p.positions[0]}>{p.positions[0]}</span></div><div className="dv-avatar">{p.name.split(/[ _.-]+/).slice(0,2).map(x=>x[0]).join('').toUpperCase()}</div><h3>{p.name}</h3><div className="dv-card-roles">{p.positions.map((r,i)=><span key={r}>{i?'2ª ':'1ª '}{r}</span>)}</div><button disabled={busy||!canPick||s.status!=='live'} onClick={()=>void act('pick',{id:p.id})}>{canPick?'Elegir jugador':'En selección'}</button></div>)}</div></div>}
type AdminProps={s:Draft;act:Act;busy:boolean};
type DraftPhase=1|2|3|4;

function configPayload(s:Draft,overrides:Record<string,unknown>={}){
 return {title:s.title,teams:s.teams.map(t=>t.name),seconds:s.seconds,offerSize:s.offerSize,autoPick:!!s.autoPick,approvalRequired:!!s.approvalRequired,scheduledAt:s.scheduledAt||'',...overrides};
}
function ManualPlayer({s,act,busy}:{s:Draft;act:Act;busy:boolean}){
 return <div className="dv-panel dv-manual"><h3>Añadir jugador manual</h3><p>También puedes inscribir a quien llegue tarde sin reabrir la lista pública.</p>
 <form onSubmit={async e=>{e.preventDefault();const form=e.currentTarget,f=new FormData(form);if(await act('manualAdd',{name:f.get('name'),positions:fromPositions(f)}))form.reset()}}>
 <label>Nombre del jugador<input name="name" required maxLength={40} minLength={2} placeholder="Ej. Dani Rojas"/></label><PositionFields/><button disabled={busy||s.status==='ready'}><Plus size={16}/> Añadir a la lista</button></form></div>;
}
function CaptainControls({s,act,busy}:AdminProps){
 const started=['live','paused','ready'].includes(s.status);
 return <div className="dv-panel"><h3>Capitanes</h3><p>El capitán ocupa una plaza en su equipo. Administración también puede elegir cuando no esté disponible.</p>
 <div className="dv-captains">{s.teams.map((t,i)=><form key={t.name+':'+(t.captainPlayerId||'')} onSubmit={e=>{e.preventDefault();void act('captain',{team:i,id:new FormData(e.currentTarget).get('id')})}}>
 <div className="dv-captain-head"><strong>{t.name}</strong><span>{t.captain?<><Check size={14}/> {t.captain}</>:'Sin capitán'}</span></div>
 <label>Capitán de {t.name}<select name="id" defaultValue={t.captainPlayerId||''} required disabled={busy}><option value="" disabled>Elegir capitán</option>{s.players.filter(p=>p.approved!==false&&(!started||t.players.some(x=>x.id===p.id))&&!s.teams.some((x,j)=>j!==i&&x.captainPlayerId===p.id)).map(p=><option key={p.id} value={p.id}>{p.name} · {p.positions.join('/')}</option>)}</select></label>
 <div className="dv-actions"><button disabled={busy}>Asignar</button>{t.captain&&<button type="button" className="ghost" disabled={busy} onClick={()=>void act('revokeCaptain',{team:i})}>Quitar</button>}</div>
 </form>)}</div></div>;
}
function RegistrationSettings({s,act,busy}:AdminProps){
 return <details className="dv-extra dv-panel"><summary>Ajustes de inscripción</summary><form key={''+s.approvalRequired+':'+s.scheduledAt} onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void act('configure',configPayload(s,{approvalRequired:f.get('approval')==='on',scheduledAt:f.get('schedule')}))}}>
 <label className="dv-check"><input type="checkbox" name="approval" defaultChecked={s.approvalRequired}/> Requerir aprobación de nuevos inscritos</label><label>Hora de apertura prevista<input name="schedule" type="datetime-local" defaultValue={s.scheduledAt||''}/></label>
 <button disabled={busy}>Guardar ajustes de inscripción</button></form></details>
}
function RegistrationPhase({s,demo,identity,act,busy,next}:{s:Draft;demo:boolean;identity:Identity;act:Act;busy:boolean;next:()=>void}){
 const approved=s.players.filter(p=>p.approved!==false).length,pending=s.players.length-approved;
 return <>
 <div className="dv-phase-grid">
 <div className="dv-main">
 <div className="dv-panel dv-registration-head"><div className="dv-section-head"><div><h2>Inscripciones</h2><p>{s.status==='open'?'La lista acepta jugadores desde la web y Twitch.':'La lista pública está cerrada. Los jugadores inscritos se conservan.'}</p></div><div className={'dv-open-pill '+(s.status==='open'?'is-open':'')}><i/>{s.status==='open'?'Abierta':'Cerrada'}</div></div>
 <div className="dv-phase-stats"><div><strong>{s.players.length}</strong><small>Inscritos</small></div><div><strong>{approved}</strong><small>Aprobados</small></div><div><strong>{pending}</strong><small>Pendientes</small></div></div>
 <div className="dv-actions"><button disabled={busy||s.status==='open'} onClick={()=>void act('open')}><Plus size={16}/> Abrir lista</button>{s.status==='open'&&<button disabled={busy} onClick={async()=>{if(await act('close'))next()}}><Lock size={16}/> Cerrar draft</button>}<button className="ghost" onClick={()=>window.open(demo?'/draft/demo?vista=visitante':'/?page=draft&vista=visitante','_blank','noopener')}>Ver como invitado</button></div>
 </div>
 <div className="dv-section-head"><h2>Lista de jugadores</h2><span>Por primera posición</span></div><PositionList s={s}/>
 <div className="dv-panel dv-admin-list"><div className="dv-section-head"><h3>Gestionar inscritos</h3>{pending>0&&<button disabled={busy} onClick={()=>void act('approveAll')}>Aprobar todos ({pending})</button>}</div>{s.players.length?s.players.map(p=><div key={p.id}><b>{p.name}</b><span>{p.positions.join(' / ')}</span><div className="dv-actions">{p.approved===false&&<button disabled={busy} onClick={()=>void act('approve',{id:p.id})}>Aprobar</button>}<button className="ghost" disabled={busy} onClick={()=>void act('remove',{id:p.id})}>Quitar</button></div></div>):<p>Todavía no hay jugadores inscritos.</p>}</div>
 </div>
 <div className="dv-admin-tools">
 <ManualPlayer s={s} act={act} busy={busy}/>
 {!demo&&s.status==='open'&&<details className="dv-panel dv-extra"><summary>{identity.entry?'Mi inscripción':'Inscribirme como jugador'}</summary><form key={identity.entry?.id||'new'} onSubmit={e=>{e.preventDefault();void act('join',{positions:fromPositions(new FormData(e.currentTarget))})}}><PositionFields first={identity.entry?.positions[0]||'MC'} second={identity.entry?.positions[1]||''}/><div className="dv-actions"><button disabled={busy}>{identity.entry?'Actualizar posiciones':'Entrar en lista'}</button>{identity.entry&&<button type="button" className="ghost" disabled={busy} onClick={()=>void act('withdraw')}>Salir de lista</button>}</div></form></details>}
 {!demo&&<DraftCountdown edition={s.edition} canManage/>}
 <RegistrationSettings s={s} act={act} busy={busy}/><Activity s={s}/>
 </div></div>
 <div className="dv-phase-footer"><p>{pending>0?`Hay ${pending} inscritos pendientes de aprobación. Se conservan al cerrar, pero no podrán ser elegidos hasta aprobarlos.`:'Al cerrar la lista no entran más jugadores por la web ni Twitch. Después podrás elegir los capitanes.'}</p><button disabled={busy} onClick={async()=>{if(s.status==='closed'||await act('close'))next()}}>{s.status==='open'?'Cerrar draft y continuar':'Siguiente: capitanes'} <ArrowRight size={17}/></button></div>
 </>;
}
function PreparationPhase({s,act,busy,back,next}:AdminProps&{back:()=>void;next:()=>void}){
 const [title,setTitle]=useState(s.title),[teamCount,setTeamCount]=useState(s.teams.length),[settingNames,setSettingNames]=useState(s.teams.map(t=>t.name).join('\n')),[seconds,setSeconds]=useState(String(s.seconds)),[cards,setCards]=useState(s.offerSize),[auto,setAuto]=useState(!!s.autoPick);
 const approved=s.players.filter(p=>p.approved!==false).length,missing=Math.max(0,s.teams.length*11-approved),capCount=s.teams.filter(t=>t.captainPlayerId&&s.players.some(p=>p.id===t.captainPlayerId&&p.approved!==false)).length;
 const teamNames=settingNames.split('\n').map(n=>n.trim()).filter(Boolean),validTeams=teamNames.length===teamCount&&new Set(teamNames.map(n=>n.toLowerCase())).size===teamCount;
 const dirty=title.trim()!==s.title||teamCount!==s.teams.length||JSON.stringify(teamNames)!==JSON.stringify(s.teams.map(t=>t.name))||Number(seconds)!==s.seconds||cards!==s.offerSize||auto!==!!s.autoPick;
 const valid=validTeams&&!!title.trim()&&title.trim().length<=80&&teamNames.every(n=>n.length<=50)&&Number.isInteger(Number(seconds))&&Number(seconds)>=15&&Number(seconds)<=180;
 const [adminFallback,setAdminFallback]=useState(false);
 return <>
 <div className="dv-panel dv-setup-summary"><div className="dv-section-head"><div><h2>Capitanes y configuración</h2><p>Inscripciones cerradas. Prepara los equipos antes de iniciar los picks.</p></div><span className="dv-open-pill"><Lock size={14}/> Lista cerrada</span></div><div className="dv-phase-stats"><div><strong>{approved}</strong><small>Jugadores aprobados</small></div><div><strong>{s.teams.length*11}</strong><small>Plazas necesarias</small></div><div><strong>{capCount}/{s.teams.length}</strong><small>Capitanes asignados</small></div></div></div>
 <div className="dv-phase-grid">
 <div className="dv-panel"><h3><Settings2 size={17}/> Configuración de picks</h3>
 <form onSubmit={async e=>{e.preventDefault();if(!valid)return;await act('configure',configPayload(s,{title:title.trim(),teams:teamNames,seconds:Number(seconds),offerSize:cards,autoPick:auto}))}}>
 <label>Título<input value={title} onChange={e=>setTitle(e.target.value)} required maxLength={80}/></label>
 <label>Número de equipos<select value={teamCount} onChange={e=>{const n=Number(e.target.value);setTeamCount(n);setSettingNames(Array.from({length:n},(_,i)=>teamNames[i]||'Equipo '+(i+1)).join('\n'))}}>{Array.from({length:15},(_,i)=>i+2).map(n=><option key={n}>{n}</option>)}</select></label>
 <label>Nombres de equipos (uno por línea)<textarea value={settingNames} rows={Math.min(teamCount+1,7)} onChange={e=>setSettingNames(e.target.value)} required/></label>
 {!validTeams&&<small className="dv-warning">Escribe {teamCount} nombres distintos.</small>}
 <div className="dv-fields"><label>Segundos por pick<input type="number" min={15} max={180} value={seconds} onChange={e=>setSeconds(e.target.value)} required/></label><label>Cartas por pick<select value={cards} onChange={e=>setCards(Number(e.target.value))}>{[3,4,5].map(n=><option key={n}>{n}</option>)}</select></label></div>
 <label className="dv-check"><input type="checkbox" checked={auto} onChange={e=>setAuto(e.target.checked)}/> Auto pick al agotarse el tiempo</label>
 <small>11 jugadores por equipo · 3-5-2 · prioridad a las posiciones inscritas.</small>
 <button disabled={busy||!valid||!dirty}>Guardar ajustes</button>{!dirty&&<small>Configuración guardada.</small>}{dirty&&<small className="dv-warning">Guarda los ajustes para continuar.</small>}</form></div>
 <CaptainControls s={s} act={act} busy={busy||dirty}/>
 </div>
 {missing>0&&<div className="dv-panel dv-phase-notice"><p>Faltan {missing} jugadores aprobados para completar {s.teams.length} equipos. Vuelve a la lista, añade jugadores manuales o ajusta el número de equipos.</p></div>}
 {capCount<s.teams.length&&<div className="dv-panel"><label className="dv-check"><input type="checkbox" checked={adminFallback} onChange={e=>setAdminFallback(e.target.checked)}/> Continuar sin todos los capitanes: administración realizará sus picks.</label></div>}
 <div className="dv-phase-footer"><button className="ghost" disabled={busy} onClick={back}><ArrowLeft size={17}/> Volver a la lista</button><button disabled={busy||dirty||missing>0||(capCount<s.teams.length&&!adminFallback)} onClick={next}>Siguiente: control de picks <ArrowRight size={17}/></button></div>
 </>;
}
function TeamProgress({s}:{s:Draft}){
 return <div className="dv-panel"><h3>Progreso de plantillas</h3>{s.teams.map(t=><div className="dv-team-progress" key={t.name}><div><strong>{t.name}</strong><small>{t.players.length}/11</small></div><div className="dv-progress"><i style={{width:100*t.players.length/11+'%'}}/></div></div>)}</div>;
}
function RecentPicks({s}:{s:Draft}){return <div className="dv-panel"><h3>Últimos picks</h3><div className="dv-events">{s.picks.slice(-10).reverse().map(p=><div key={p.pick}><time>#{p.pick}</time><b>{p.name}</b><span>{p.team}</span></div>)}{!s.picks.length&&<p>Aún no hay picks.</p>}</div></div>}
function PickPhase({s,demo,act,busy,back,next,simulate,running}:AdminProps&{demo:boolean;back:()=>void;next:()=>void;simulate:()=>void;running:boolean}){
 const active=s.status==='live'||s.status==='paused',approved=s.players.filter(p=>p.approved!==false).length,missing=Math.max(0,s.teams.length*11-approved),ready=s.status==='ready',locked=busy||running;
 return <>
 {s.status==='closed'&&<div className="dv-panel dv-pick-start"><div><h2>Control de picks</h2><p>Todo listo para empezar cuando tú decidas. La cuenta atrás de los turnos no arranca hasta pulsar Iniciar picks.</p></div><div className="dv-phase-stats"><div><strong>{s.teams.length}</strong><small>Equipos</small></div><div><strong>{s.offerSize}</strong><small>Cartas por turno</small></div><div><strong>{s.seconds}s</strong><small>Por pick</small></div></div>{missing>0&&<p className="dv-warning">Faltan {missing} jugadores aprobados.</p>}<button disabled={locked||missing>0} onClick={()=>void act('start')}><Play size={17}/> Iniciar picks</button></div>}
 {active&&<div className="dv-phase-grid"><div className="dv-main"><Picks s={s} canPick act={act} busy={locked}/><RecentPicks s={s}/></div><div className="dv-admin-tools">
 <div className="dv-panel"><h3>Control en directo</h3><div className="dv-actions"><button disabled={locked||s.status!=='live'} onClick={()=>void act('pause')} className="ghost"><Pause size={16}/> Pausar</button><button disabled={locked||s.status!=='paused'} onClick={()=>void act('resume')}>Reanudar</button><button disabled={locked||s.status!=='live'} onClick={()=>void act('auto')}>Auto pick</button><button disabled={locked||s.status!=='live'} onClick={()=>void act('extend')} className="ghost">+30 s</button><button disabled={locked||!s.picks.length} onClick={()=>void act('undo')} className="ghost">Deshacer último</button></div>{demo&&<button disabled={locked||s.status!=='live'} onClick={simulate}><Play size={16}/> {running?'Simulando…':'Simular todos los picks'}</button>}</div>
 <TeamProgress s={s}/>
 <details className="dv-panel dv-extra"><summary>Añadir jugador de última hora</summary><ManualPlayer s={s} act={act} busy={locked}/></details>
 <details className="dv-panel dv-extra"><summary>Gestionar capitanes</summary><CaptainControls s={s} act={act} busy={locked}/></details><Activity s={s}/>
 </div></div>}
 {s.status==='closed'&&<div className="dv-phase-grid"><div className="dv-panel"><h3>Capitanes confirmados</h3>{s.teams.map(t=><div className="dv-history" key={t.name}><b>{t.name}</b><span>{t.captain||'Administración'}</span></div>)}</div><ManualPlayer s={s} act={act} busy={locked}/></div>}
 {ready&&<><div className="dv-panel dv-completion"><Check size={28}/><div><h2>Todos los picks completados</h2><p>Los {s.teams.length} equipos tienen sus 11 jugadores. Ya puedes consultar las alineaciones.</p></div></div><TeamProgress s={s}/><RecentPicks s={s}/></>}
 <div className="dv-phase-footer">{s.status==='closed'?<button className="ghost" disabled={locked} onClick={back}><ArrowLeft size={17}/> Volver a los capitanes</button>:<p>{ready?'Plantillas completas.':'La selección de equipos se desbloquea al completar todos los picks.'}</p>}<button disabled={!ready||locked} onClick={next}>Siguiente: ver equipos <ArrowRight size={17}/></button></div>
 </>;
}
function TeamsPhase({s,act,busy,back}:AdminProps&{back:()=>void}){
 const selected=new Set(s.teams.flatMap(t=>t.players.map(p=>p.id))),unselected=s.players.filter(p=>!selected.has(p.id));
 return <>
 <div className="dv-panel dv-completion"><Check size={28}/><div><h2>Equipos y onces definitivos</h2><p>{s.teams.length} equipos de 11 · formación 3-5-2 · {unselected.length} sin seleccionar</p></div><button onClick={()=>saveLineups(s.teams,s.title)}><Download size={17}/> Descargar onces</button></div>
 <div className="dv-pitches dv-final-pitches">{s.teams.map(t=><Pitch team={t} key={t.name}/>)}</div>
 {unselected.length>0&&<details className="dv-extra dv-panel"><summary>Jugadores sin seleccionar ({unselected.length})</summary><div className="dv-unselected">{unselected.map(p=><span key={p.id}>{p.name} · {p.positions.join('/')}</span>)}</div></details>}
 <div className="dv-panel"><h3>Finalizar edición</h3><p>Guarda el resultado cuando hayan jugado. Esto archiva el Draft y prepara una nueva edición.</p><form onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);if(confirm('¿Guardar el resultado y cerrar esta edición?'))void act('finish',{winner:f.get('winner'),scores:f.get('scores'),mvp:f.get('mvp')})}}><label>Campeón<select name="winner">{s.teams.map(t=><option key={t.name}>{t.name}</option>)}</select></label><div className="dv-fields"><label>Resultados<input name="scores" placeholder="2-1"/></label><label>MVP<select name="mvp"><option value="">Sin MVP</option>{s.teams.flatMap(t=>t.players).map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label></div><button disabled={busy}>Guardar resultado</button></form></div>
 <div className="dv-phase-footer"><button className="ghost" disabled={busy} onClick={back}><ArrowLeft size={17}/> Volver al resumen de picks</button><button className="ghost" disabled={busy||!s.picks.length} onClick={()=>{if(confirm('¿Deshacer el último pick? El draft volverá a estar pausado.'))void act('undo')}}>Deshacer último pick</button></div>
 </>;
}
function Integrations(){
 const [twitch,setTwitch]=useState(''),[channel,setChannel]=useState('losintocablesfc'),[links,setLinks]=useState<{id:string;name:string;requested_ea:string;link_status:string}[]>([]);
 return <details className="dv-extra dv-panel"><summary>Integraciones del club</summary><div className="dv-extra-content"><label>Canal de Twitch<input value={channel} onChange={e=>setChannel(e.target.value)} /></label><div className="dv-actions"><button className="ghost" onClick={async()=>{try{const j=await api<{status?:string;channel?:string;remoteStatus?:string;connected?:boolean}>('/draft/api/twitch/status');setTwitch(j.channel?'Twitch: '+j.channel+' · '+(j.remoteStatus||j.status||''):JSON.stringify(j))}catch(e){setTwitch((e as Error).message)}}}><Radio size={16}/> Estado Twitch</button><button className="ghost" onClick={async()=>{try{const j=await api<{authorizationUrl?:string;url?:string}>('/draft/api/twitch/setup',{channel});const u=j.authorizationUrl||j.url;if(u)location.assign(u);else setTwitch('No se pudo generar la autorización')}catch(e){setTwitch((e as Error).message)}}}>Conectar Twitch</button><button className="ghost" onClick={()=>void navigator.clipboard.writeText(location.origin+'/draft/obs').then(()=>setTwitch('URL OBS copiada')).catch(()=>setTwitch(location.origin+'/draft/obs'))}>Copiar URL OBS</button><button className="ghost" onClick={()=>void api<{accounts:typeof links}>('/draft/api/admin/accounts').then(j=>setLinks(j.accounts)).catch(e=>setTwitch(e.message))}>Solicitudes EA</button></div>{links.filter(x=>x.link_status==='pending'&&x.requested_ea).map(x=><div key={x.id}><p>{x.name} → {x.requested_ea}</p><button onClick={()=>void api('/draft/api/admin/link',{id:x.id,action:'approve',ea:x.requested_ea}).then(()=>setLinks(ls=>ls.filter(a=>a.id!==x.id))).catch(e=>setTwitch(e.message))}>Aprobar</button> <button className="ghost" onClick={()=>void api('/draft/api/admin/link',{id:x.id,action:'reject',ea:x.requested_ea}).then(()=>setLinks(ls=>ls.filter(a=>a.id!==x.id))).catch(e=>setTwitch(e.message))}>Rechazar</button></div>)}</div>{twitch&&<p role="status">{twitch}</p>}</details>;
}
function DraftAdminWizard({s,demo,identity,act,busy,reload}:{s:Draft;demo:boolean;identity:Identity;act:Act;busy:boolean;reload:()=>Promise<void>}){
 const [requested,setRequested]=useState<DraftPhase|null>(null),[running,setRunning]=useState(false),[simulationError,setSimulationError]=useState('');
 const demoRunRef=useRef(false),wizardRef=useRef<HTMLDivElement>(null),lastPhase=useRef<DraftPhase|null>(null);
 useEffect(()=>()=>{demoRunRef.current=false},[]);
 useEffect(()=>{if(s.status==='open')setRequested(1);if(s.status==='live'||s.status==='paused')setRequested(3)},[s.status]);
 // The stored room status always takes precedence over local navigation.
 // No wizard navigation starts a timer, clears players, or changes the real room.
 const phase:DraftPhase=s.status==='open'?1:s.status==='closed'?(requested===1||requested===2||requested===3?requested:s.players.length?2:1):s.status==='ready'?(requested===3?3:4):3;
 useEffect(()=>{if(lastPhase.current!==null&&lastPhase.current!==phase)wizardRef.current?.scrollIntoView({block:'start'});lastPhase.current=phase},[phase]);
 const started=['live','paused','ready'].includes(s.status),locked=busy||running;
 const steps=[{title:'Inscripciones',icon:Users},{title:'Capitanes y ajustes',icon:Shield},{title:'Control de picks',icon:ListChecks},{title:'Equipos y onces',icon:Flag}];
 async function simulate(){
  if(!demo||running||s.status!=='live')return;
  setRunning(true);setSimulationError('');demoRunRef.current=true;
  try{
   let state=await api<Draft>('/draft/demo/api/state');
   while(demoRunRef.current&&state.status==='live'){
    state=(await api<{state:Draft}>('/draft/demo/api/action',{type:'auto'})).state;
    await new Promise(r=>setTimeout(r,200));
   }
   if(demoRunRef.current)await reload();
  }catch(e){if(demoRunRef.current)setSimulationError((e as Error).message)}
  finally{if(demoRunRef.current)setRunning(false);demoRunRef.current=false}
 }
 return <div ref={wizardRef} className="dv-wizard" data-draft-phase={phase}>
 <nav className="dv-stepper" aria-label="Fases del draft">{steps.map(({title,icon:Icon},i)=>{const n=(i+1) as DraftPhase,current=phase===n,complete=n<phase,allowed=!started&&(n===1||n===2)&&n<phase||s.status==='ready'&&n===3&&phase===4;return <button key={title} type="button" className={'dv-step'+(current?' current':'')+(complete?' complete':'')} aria-current={current?'step':undefined} disabled={locked||!allowed} onClick={()=>setRequested(n)}><span className="dv-step-number">{complete?<Check size={19}/>:<Icon size={19}/>}</span><span className="dv-step-copy"><small>Fase {n}</small><strong>{title}</strong></span>{current&&<span className="dv-step-active"/>}</button>})}</nav>
 {phase===1&&<RegistrationPhase s={s} demo={demo} identity={identity} act={act} busy={locked} next={()=>setRequested(2)}/>}
 {phase===2&&<PreparationPhase key={JSON.stringify(configPayload(s))} s={s} act={act} busy={locked} back={()=>setRequested(1)} next={()=>setRequested(3)}/>}
 {phase===3&&<PickPhase s={s} demo={demo} act={act} busy={busy} back={()=>setRequested(2)} next={()=>setRequested(4)} simulate={()=>void simulate()} running={running}/>}
 {phase===4&&<TeamsPhase s={s} act={act} busy={locked} back={()=>setRequested(3)}/>}
 {simulationError&&<div className="dv-error" role="alert">{simulationError}</div>}
 {!demo&&<Integrations/>}
 </div>;
}

const chatCommands = [
 ['!draft','Abrir la web del Draft'],
 ['!entrar portero','Portero'],
 ['!entrar defensa','Defensa'],
 ['!entrar medio','Medio'],
 ['!entrar carr','Carrilero'],
 ['!entrar dc','Delantero'],
 ['!entrar medio dc','Ejemplo: dos posiciones'],
 ['!salir','Cancelar inscripción'],
 ['!vincular CÓDIGO','Verificar tu Twitch con el código del perfil'],
] as const;
function TwitchCommands({open}:{open:boolean}){
 return <section className="dv-panel dv-chat-commands" aria-labelledby="dv-chat-title">
  <div className="dv-chat-heading"><div><Twitch size={22} aria-hidden="true"/><h2 id="dv-chat-title">Comandos de Twitch</h2></div><a href="https://www.twitch.tv/losintocablesfc/chat" target="_blank" rel="noopener noreferrer">Abrir chat <ExternalLink size={15}/></a></div>
  <p>{open?'Escríbelos en el chat de losintocablesfc. Puedes elegir hasta dos posiciones.':'La lista está cerrada. Podrás entrar o salir cuando se abra la inscripción.'}</p>
  <div className="dv-chat-grid">{chatCommands.map(([command,label])=><div key={command}><code>{command}</code><span>{label}</span></div>)}</div>
  <p>Si repites !entrar, se actualizan tus posiciones sin duplicar la inscripción. Si tienes cuenta web, vincula tu Twitch desde el perfil para compartir la misma inscripción.</p>
 </section>
}

export function DraftSection({admin=false,demo:initialDemo=false,visitor=false}:{admin?:boolean;demo?:boolean;visitor?:boolean}){
 const [demo,setDemo]=useState(initialDemo),[s,setS]=useState<Draft|null>(null),[identity,setIdentity]=useState<Identity>({role:'guest'}),[busy,setBusy]=useState(false),[error,setError]=useState(''),[view,setView]=useState<'room'|'history'|'ranking'>('room');
 const endpoint=demo?'/draft/demo/api':'/draft/api',generation=useRef(0),working=useRef(false);
 const reload=useCallback(async()=>{const id=generation.current;try{const [state,me]=await Promise.all([api<Draft>(endpoint+'/state'),visitor?Promise.resolve({role:'guest'} as Identity):api<Identity>(endpoint+'/session')]);if(id===generation.current){setS(old=>!old||state.version>=old.version?state:old);setIdentity(me)}}catch(e){if(id===generation.current)setError((e as Error).message)}},[endpoint,visitor]);
 useEffect(()=>{generation.current++;setS(null);setError('');void reload();const timer=setInterval(()=>void reload(),2500);return()=>{generation.current++;clearInterval(timer)}},[reload]);
 const act:Act=async(type,data={})=>{if(working.current)return false;working.current=true;setBusy(true);setError('');const id=generation.current;try{const j=await api<{state:Draft}>(endpoint+'/action',{type,...data});if(id===generation.current){setS(old=>!old||j.state.version>=old.version?j.state:old);void reload()}return true}catch(e){if(id===generation.current)setError((e as Error).message);return false}finally{working.current=false;setBusy(false)}};
 if(!s)return <section className="dv"><style>{arenaStyle}</style><div className="dv-panel">{error||'Cargando el draft del club…'}</div></section>;
 const isAdmin=identity.role==='admin',canManage=admin&&isAdmin,active=s.status==='live'||s.status==='paused',canPick=canManage||(identity.captainTeam===nextTurn(s)&&s.status==='live'&&(s.deadline||0)>Date.now()),approved=s.players.filter(p=>p.approved!==false).length,activeTeams=s.teams.some(t=>t.players.length>0),isMember=['player','admin'].includes(identity.role);
 return <section className={'dv'+(canManage?' dv-admin':'')} data-draft-native="true"><style>{arenaStyle}</style><div className="dv-banner"><div className="dv-banner-copy"><div className="dv-status"><i className={s.status}/>{names[s.status]}{demo&&' · PRUEBA'}</div><h1>{canManage?'Control del draft':'Draft Los Intocables'}</h1><p>{s.title} · Edición {s.edition} · 3-5-2</p></div><div className="dv-banner-stats"><div><Users size={20}/><b>{s.players.length}</b><span>Inscritos</span></div><div><Shield size={20}/><b>{s.teams.length}</b><span>Equipos</span></div><div><Clock3 size={20}/><b>{s.seconds}s</b><span>Por pick</span></div></div></div>
 {!demo&&!admin&&<div className="dv-stream-link"><a href="https://www.twitch.tv/losintocablesfc" target="_blank" rel="noopener noreferrer"><Twitch size={21} aria-hidden="true"/><span>Ver el directo en Twitch</span><ExternalLink size={15} aria-hidden="true"/></a></div>}
 {!demo&&!canManage&&(s.status==='open'||s.status==='closed')&&<DraftCountdown key={s.edition+':public'} edition={s.edition} canManage={false}/>}
 {error&&<div className="dv-error" role="alert">{error}<button className="ghost" onClick={()=>{setError('');void reload()}}><RefreshCw size={14}/> Reintentar</button></div>}
 {admin&&!isAdmin?<div className="dv-panel">Acceso de administración requerido.</div>:<><div className="dv-tabs"><button className={view==='room'?'selected':''} onClick={()=>setView('room')}>Sala</button><button className={view==='history'?'selected':''} onClick={()=>setView('history')}>Historial</button><button className={view==='ranking'?'selected':''} onClick={()=>setView('ranking')}>Ranking</button>{canManage&&<div className="dv-demo-actions">{demo&&<><b className="dv-demo-label">PRUEBA · {s.players.length} ficticios · {s.teams.length} equipos</b><button disabled={busy} className="ghost" onClick={()=>void act('resetDemo')}>Reiniciar prueba</button></>}<button disabled={busy} className="ghost" onClick={()=>{generation.current++;setDemo(!demo);setView('room');setS(null)}}>{demo?'Volver al draft real':'Abrir prueba'}</button></div>}</div>
 <div className="dv-content"><div className="dv-main">{view==='room'?(canManage?<DraftAdminWizard key={endpoint+':'+s.edition} s={s} demo={demo} identity={identity} act={act} busy={busy} reload={reload}/>:<>{s.status==='open'&&!demo&&<div className="dv-panel dv-join"><div><h2>{identity.entry?'Estás en la lista':'Apúntate al draft'}</h2><p>{identity.entry?'Puedes actualizar tus posiciones mientras esté abierta.':'Elige tus posiciones preferidas.'}</p></div>{isMember&&!visitor?<form key={identity.entry?.id||'new'} onSubmit={e=>{e.preventDefault();void act('join',{positions:fromPositions(new FormData(e.currentTarget))})}}><PositionFields first={identity.entry?.positions[0]||'MC'} second={identity.entry?.positions[1]||''}/><div className="dv-actions"><button disabled={busy}>{identity.entry?'Actualizar posiciones':'Entrar en lista'}</button>{identity.entry&&<button type="button" className="ghost" disabled={busy} onClick={()=>void act('withdraw')}>Salir de lista</button>}</div></form>:<button onClick={()=>location.assign('/login?next='+encodeURIComponent('/?page=draft'))}>Iniciar sesión en Los Intocables</button>}</div>}{s.status==='closed'&&<div className="dv-panel"><h2>Inscripción cerrada</h2><p>{s.scheduledAt?'Próxima apertura prevista: '+s.scheduledAt.replace('T',' · '):'Espera a que administración abra la próxima lista.'}</p></div>}
 {!demo&&!admin&&<TwitchCommands open={s.status==='open'}/>}
 {active&&<Picks s={s} canPick={canPick} act={act} busy={busy}/>}
 <div className="dv-section-head"><h2>Lista de jugadores</h2><span>{approved} aprobados · {s.players.length-approved} pendientes</span></div><PositionList s={s}/>

 {activeTeams&&<><div className="dv-section-head"><h2>Plantillas</h2>{s.status==='ready'&&<button onClick={()=>saveLineups(s.teams,s.title)}><Download size={16}/> Descargar onces</button>}</div><div className="dv-pitches">{s.teams.map(t=><Pitch team={t} key={t.name}/>)}</div>{s.status==='ready'&&<p className="dv-hint">{s.players.length-s.teams.length*11} jugadores quedan sin seleccionar.</p>}</>}
 {s.picks.length>0&&<div className="dv-panel"><h3>Últimos picks</h3><div className="dv-events">{s.picks.slice(-10).reverse().map(p=><div key={p.pick}><time>#{p.pick}</time><b>{p.name}</b><span>{p.team}</span></div>)}</div></div>}<Activity s={s}/></>):view==='history'?<div className="dv-panel"><h2>Historial de ediciones</h2>{s.history.length?s.history.map(h=><div className="dv-history" key={h.edition}><div><b>{h.title}</b><p>Edición {h.edition} · Ganador: {h.winner} {h.scores||''}</p></div><button className="ghost" onClick={()=>saveLineups(h.teams,h.title)}><Download size={15}/> Onces</button></div>):<p>Aún no hay ediciones finalizadas.</p>}</div>:<div className="dv-panel"><h2>Ranking Elo</h2>{s.rankings.length?[...s.rankings].sort((a,b)=>(b.elo||0)-(a.elo||0)).map((p,i)=><div className="dv-history" key={p.name}><b>{i+1}. {p.name}</b><span>{p.elo} Elo · {p.wins||0} victorias</span></div>):<p>El ranking estará disponible al finalizar la primera edición.</p>}</div>}</div></div></>}
 </section>
}
