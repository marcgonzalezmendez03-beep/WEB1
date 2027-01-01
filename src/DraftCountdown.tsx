import {useEffect,useState} from 'react';
import {Clock3} from 'lucide-react';

type Schedule={edition:number;localTime:string;startsAt:number|null};
const dateFormat=new Intl.DateTimeFormat('es-ES',{dateStyle:'long',timeStyle:'short',timeZone:'Europe/Madrid'});
const pad=(n:number)=>String(n).padStart(2,'0');
const css=`
.dv .dc-countdown{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;padding:16px 20px;border-radius:12px;border:1px solid #d5ef9e69;background:linear-gradient(120deg,#172e3c,#193c39);color:#eaf5e4}
.dv .dc-copy{min-width:0;display:grid;gap:5px}.dv .dc-copy h2{display:flex;align-items:center;gap:8px;font-size:19px;color:#eff8e8}.dv .dc-copy svg{color:#d1f89c}.dv .dc-copy p{color:#c3d6c9;font-size:13px}.dv .dc-digits{display:grid;grid-template-columns:repeat(4,minmax(45px,1fr));gap:7px}.dv .dc-digits>div{display:grid;gap:3px;text-align:center;padding:8px 10px;border:1px solid #cfe7bc30;border-radius:8px;background:#0d2128aa}.dv .dc-digits b{font-size:clamp(23px,3vw,34px);line-height:1;font-variant-numeric:tabular-nums;color:#d1f89c}.dv .dc-digits small{font-size:10px;color:#dbe8da;letter-spacing:.03em}
.dv .dc-control{display:grid;gap:10px}.dv .dc-control form{grid-template-columns:minmax(0,1fr) auto!important;align-items:end!important}.dv .dc-control .dv-actions{align-items:center}.dv .dc-control .dc-error{color:#ffb0ac}
@media(max-width:620px){.dv .dc-countdown{padding:14px}.dv .dc-digits{width:100%;gap:5px}.dv .dc-digits>div{padding:8px 3px}.dv .dc-control form{grid-template-columns:1fr!important}}
`;

// Visual clock only. The existing room state, registration and pick deadline
// never depend on this component or on the independent schedule endpoint.
export function DraftCountdown({edition,canManage}:{edition:number;canManage:boolean}){
 const [schedule,setSchedule]=useState<Schedule|null>(null);
 const [now,setNow]=useState(Date.now);
 const [input,setInput]=useState('');
 const [working,setWorking]=useState(false);
 const [message,setMessage]=useState('');
 const [error,setError]=useState('');
 useEffect(()=>{
  let alive=true;
  const controller=new AbortController();
  const refresh=async()=>{
   try{
    const response=await fetch('/api/draft-countdown?edition='+edition,{cache:'no-store',credentials:'same-origin',signal:controller.signal});
    if(!response.ok)throw Error('No se pudo consultar la hora.');
    const data=await response.json() as Schedule;
    if(alive&&data.edition===edition){
     setSchedule(data);
     if(!canManage)setError('');
    }
   }catch{if(alive&&canManage)setError('No se pudo consultar la hora. Recarga la página para volver a intentarlo.')}
  };
  void refresh();
  // Do not poll in administration while editing the datetime field.
  const poll=canManage?undefined:window.setInterval(refresh,15000);
  const tick=window.setInterval(()=>setNow(Date.now()),1000);
  return()=>{alive=false;controller.abort();if(poll!==undefined)window.clearInterval(poll);window.clearInterval(tick)};
 },[edition,canManage]);
 useEffect(()=>{if(schedule?.edition===edition)setInput(schedule.localTime)},[schedule?.edition,schedule?.localTime,edition]);
 async function save(localTime:string){
  setWorking(true);setError('');setMessage('');
  try{
   const response=await fetch('/api/draft-countdown',{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({edition,localTime})});
   const data=await response.json();
   if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'No se pudo guardar la hora.');
   setSchedule(data as Schedule);setInput(data.localTime);setMessage(localTime?'Hora del contador guardada.':'Contador desactivado.');
  }catch(e){setError((e as Error).message)}finally{setWorking(false)}
 }
 const target=schedule?.edition===edition?schedule.startsAt:null;
 const seconds=target===null?0:Math.max(0,Math.ceil((target-now)/1000));
 const units=[['Días',Math.floor(seconds/86400)],['Horas',Math.floor(seconds/3600)%24],['Min',Math.floor(seconds/60)%60],['Seg',seconds%60]] as const;
 if(!canManage&&target===null)return null;
 return <><style>{css}</style>{target!==null&&<section className="dc-countdown" aria-label="Cuenta atrás del draft"><div className="dc-copy"><h2><Clock3 size={20}/> {seconds>0?'El draft comienza en':'Hora prevista alcanzada'}</h2><p>{dateFormat.format(target)} · hora de Madrid{seconds===0?' · pendiente de inicio manual':''}</p></div><div className="dc-digits" role="timer" aria-label="Tiempo restante">{units.map(([label,value])=><div key={label}><b>{pad(value)}</b><small>{label}</small></div>)}</div></section>}
 {canManage&&<section className="dv-panel dc-control"><h3>Cuenta atrás del Draft</h3><p>Solo cambia el contador visible. No abre inscripciones ni inicia, pausa o modifica los picks.</p><form onSubmit={e=>{e.preventDefault();void save(input)}}><label>Fecha y hora de inicio (Madrid)<input type="datetime-local" value={input} onChange={e=>setInput(e.target.value)} required disabled={working||schedule===null}/></label><div className="dv-actions"><button disabled={working||schedule===null}>Guardar hora</button><button type="button" className="ghost" disabled={working||schedule===null||target===null} onClick={()=>void save('')}>Quitar contador</button></div></form>{message&&<p role="status">{message}</p>}{error&&<p role="alert" className="dc-error">{error}</p>}</section>}
 </>;
}
