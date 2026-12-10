import {useEffect,useState} from 'react';
type Goal={time:number;score:string};
type Scan={status:string;seconds:number;goals:Goal[];error?:string};
export function GoalScanner({url,duration,disabled,onSelect,onReset,onGoals}:{url:string;duration:number;disabled:boolean;onSelect:(time:number)=>void;onReset:()=>void;onGoals?:(times:number[])=>void}){
 const [state,setState]=useState<Scan>({status:'idle',seconds:0,goals:[]}),[error,setError]=useState('');
 const key=url.split('/').pop();
 useEffect(()=>{setState({status:'idle',seconds:0,goals:[]});setError('');if(!key)return;let active=true;const poll=async()=>{try{const r=await fetch('/api/twitch/analysis/'+key);if(!r.ok)throw Error('Sesión no disponible');const data:Scan=await r.json();if(active){setState(data);onGoals?.(data.goals.map(g=>g.time));setError('')}}catch(e){if(active)setError(String(e))}};void poll();const timer=setInterval(()=>void poll(),3000);return()=>{active=false;clearInterval(timer)}},[key,onGoals]);
 const start=async()=>{onReset();setError('');try{const r=await fetch('/api/twitch/analyze/'+key,{method:'POST'});const data=await r.json();if(!r.ok)throw Error(data.detail||'No se pudo iniciar');setState(data)}catch(e){setError(String(e))}};
 const progress=duration>0?Math.min(100,state.seconds/duration*100):0;
 return <section style={{padding:'16px 0'}}><button disabled={!key||disabled||state.status==='running'} onClick={()=>void start()}>{state.status==='running'?'Analizando en servidor…':'Detectar todos los goles de LIN'}</button><progress max={100} value={state.status==='done'?100:progress} style={{width:'100%'}}/><p>{state.status==='running'?'Puedes cerrar la web. El servidor continúa. ':''}{Math.floor(state.seconds/60)} min analizados · {state.goals.length} goles candidatos</p>{(error||state.error)&&<p role="alert">{error||state.error}</p>}{state.goals.map((g,i)=><button key={i} disabled={disabled} onClick={()=>onSelect(g.time)} style={{display:'block',width:'100%',padding:12,marginBottom:8}}>Gol {i+1} · {g.score} · {Math.floor(g.time/60)}:{String(Math.floor(g.time%60)).padStart(2,'0')}</button>)}</section>
}
