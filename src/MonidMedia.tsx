import {useEffect,useState} from 'react';
import {RefreshCw, Youtube, Video, ExternalLink, ShieldCheck} from 'lucide-react';

type Item={url:string;title:string;thumbnail:string;views:number|null;likes:number|null;posted_at:string};
type Source={status:string;items?:Item[];updated_at?:string;message?:string};
type Feed={configured:boolean;cost_limit:number;sources:Record<string,Source>};
const names:Record<string,string>={youtube:'YouTube',tiktok:'TikTok'};
const fmt=(n:number|null)=>n===null?'—':new Intl.NumberFormat('es-ES',{notation:'compact'}).format(n);
function date(value?:string){if(!value)return 'Sin actualizar';const d=new Date(value);return isNaN(d.getTime())?'Sin fecha':d.toLocaleString('es-ES',{dateStyle:'short',timeStyle:'short'})}
function safe(value:string){try{return new URL(value).protocol==='https:'?value:''}catch{return ''}}
export function MonidMedia(){
 const [feed,setFeed]=useState<Feed|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const load=async(refresh=false)=>{
  setBusy(true);setError('');
  try{
   const r=await fetch('/api/monid/media'+(refresh?'/refresh':''),{method:refresh?'POST':'GET',credentials:'same-origin',cache:'no-store',headers:refresh?{'X-Intocables-Monid':'1'}:{}});
   if(!r.ok)throw Error(r.status===401?'Inicia sesión como administrador.':r.status===503?'Configura Monid en el servidor.':'No se pudo actualizar el contenido.');
   setFeed(await r.json());
  }catch(e){setError(e instanceof Error?e.message:'No disponible.')}finally{setBusy(false)}
 };
 useEffect(()=>{void load();const timer=setInterval(()=>void load(),300000);return()=>clearInterval(timer)},[]);
 return <section className="mh-social">
  <div className="mh-toolbar"><div><h3>Publicaciones del club</h3><p>Últimos vídeos de las cuentas oficiales conectadas.</p></div><div className="mh-controls"><span className="mh-free"><ShieldCheck size={16}/> Solo gratuito</span><button className="mh-action" onClick={()=>void load(true)} disabled={busy||!feed?.configured}><RefreshCw size={16}/> {busy?'Actualizando…':'Actualizar'}</button></div></div>
  {error&&<p role="alert" className="mh-notice">{error}</p>}
  {feed&&!feed.configured&&<p className="mh-notice">Monid no está configurado. Añade la clave al backend; no se ha realizado ninguna consulta de pago.</p>}
  {(['youtube','tiktok'] as const).map(platform=>{const source=feed?.sources?.[platform],list=source?.items||[];return <section className="mh-source" key={platform}>
   <div className="mh-source-head"><div className="mh-platform">{platform==='youtube'?<Youtube size={23}/>:<Video size={23}/>}<h4>{names[platform]}</h4></div><span className={source?.status==='ok'?'mh-ok':'mh-muted'}>{source?.status==='ok'?'Sincronizado':source?.status==='error'?'Consulta no confirmada':source?.status==='not_configured'?'Cuenta sin configurar':'Pendiente'} · {date(source?.updated_at)}</span></div>
   {source?.message&&<p className="mh-notice">{source.message} {list.length?'Se conserva la última consulta válida.':''}</p>}
   {list.length?<div className="mh-video-grid">{list.map((item,i)=>{const url=safe(item.url);return url?<a className="mh-video" key={url+i} href={url} target="_blank" rel="noopener noreferrer"><div className="mh-thumb">{safe(item.thumbnail)?<img src={item.thumbnail} alt="" loading="lazy" referrerPolicy="no-referrer"/>:<Video size={32}/>}<span><ExternalLink size={15}/></span></div><div className="mh-video-text"><strong>{item.title}</strong><small>{fmt(item.views)} vistas · {fmt(item.likes)} me gusta</small></div></a>:null})}</div>:<p className="mh-empty">{source?.status==='not_configured'?'Configura la cuenta oficial en el servidor.':busy?'Consultando publicaciones…':'No hay publicaciones confirmadas.'}</p>}
  </section>})}
 </section>
}
export const mediaHubStyle=`
.mh-shell{--mh-accent:#d8b260;--mh-surface:#15171e;--mh-border:#ffffff1a;display:grid;gap:18px}
.mh-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;flex-wrap:wrap;background:radial-gradient(ellipse at 85% 10%,#45371d 0,transparent 58%),linear-gradient(125deg,#181b25,#101218 75%);border:1px solid #ffffff20;border-radius:16px;padding:clamp(22px,5vw,45px);overflow:hidden}
.mh-kicker{font-size:11px;letter-spacing:.15em;font-weight:800;color:#e5c47c}.mh-hero h2{font-family:'Barlow Condensed',Impact,sans-serif;font-size:clamp(44px,7vw,82px);line-height:1;margin:12px 0}.mh-hero p,.mh-toolbar p{color:#b7b9c3;margin:0;font-size:13px}
.mh-action{display:inline-flex!important;align-items:center;gap:7px;justify-content:center;color:#fff!important;background:#896526!important;border:1px solid #c8a05a!important;border-radius:8px;padding:10px 15px;font-size:12px;font-weight:800;text-decoration:none}.mh-action:disabled{opacity:.45;cursor:not-allowed}
.mh-tabs{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px}.mh-tabs button{min-width:0;text-align:left;background:#191b23;border:1px solid var(--mh-border);border-radius:10px;padding:14px;color:#f5f5f7;transition:background .15s}.mh-tabs.mh-compact{grid-template-columns:repeat(auto-fit,minmax(104px,1fr));gap:6px}.mh-tabs.mh-compact button{padding:10px}.mh-tabs button.mh-active{border-color:#d8b260;background:#352b1b;box-shadow:inset 0 -2px #d8b260}.mh-tabs button strong,.mh-tabs button small{display:block}.mh-tabs button small{color:#a7aab6;margin-top:5px;font-size:11px}
.mh-social{display:grid;gap:15px}.mh-toolbar,.mh-source-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.mh-toolbar h3{margin:0 0 6px;font-size:25px}.mh-controls,.mh-platform{display:flex;align-items:center;gap:9px;flex-wrap:wrap}.mh-free,.mh-ok{color:#81dba6;font-size:12px;display:inline-flex;align-items:center;gap:5px}.mh-muted{color:#b4b5c0;font-size:12px}.mh-source{padding:18px;border:1px solid var(--mh-border);background:var(--mh-surface);border-radius:12px}.mh-source h4{margin:0;font-size:19px}.mh-platform svg{color:#e5c47c}.mh-video-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,210px),1fr));gap:12px;margin-top:15px}.mh-video{display:block;min-width:0;border:1px solid var(--mh-border);border-radius:9px;overflow:hidden;background:#1d2029;color:#fff!important;text-decoration:none}.mh-thumb{position:relative;display:grid;place-items:center;aspect-ratio:16/9;background:#252936;color:#aaa}.mh-thumb img{width:100%;height:100%;object-fit:cover;position:absolute;inset:0}.mh-thumb span{position:absolute;bottom:8px;right:8px;background:#000a;border-radius:6px;padding:6px;color:white}.mh-video-text{padding:11px;display:grid;gap:7px}.mh-video-text strong{font-size:13px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}.mh-video-text small,.mh-empty{color:#aeb0bc;font-size:12px}.mh-notice{border:1px solid #c3925344;background:#3c2d20;color:#efcba2;padding:12px;border-radius:8px;font-size:12px}.mh-empty{padding:20px 0;margin:0}
@media(max-width:600px){.mh-tabs{grid-template-columns:repeat(2,minmax(0,1fr))}.mh-tabs button{padding:11px}.mh-source{padding:13px}.mh-toolbar{align-items:flex-start}}
`;
