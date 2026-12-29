import {useEffect,useMemo,useRef,useState} from 'react';
import {Clapperboard,Download,Film,ImagePlus,Monitor,Music2,Pause,Play,RotateCcw,Settings2,Sparkles,Upload,Video, X} from 'lucide-react';
import {portraitUrl} from './playerPortraits';
import {exactCrest,exactKit,loadStudioImage,STUDIO_ASSETS,Studio3DRenderer,uploadedArt,type StudioVisual} from './Studio3DRenderer';
import {exportSize,KIT_NAMES,codecOrder,SET_NAMES,shotAt,targetBitrate,type StudioFormat,type StudioFps,type StudioQuality,type StudioSet} from './studio3DSettings';
import './studio3D.css';
type Slot={dorsal:string;kit:number;set:StudioSet;custom:HTMLImageElement|null};
type Art={canvas:HTMLCanvasElement;label:string};
type ExportResult={url:string;name:string;size:number;type:string};
type Job={cancel:()=>void};
const INITIAL:Slot[]=[{dorsal:'18',kit:0,set:'locker',custom:null},{dorsal:'1',kit:1,set:'stadium',custom:null},{dorsal:'11',kit:2,set:'tunnel',custom:null}];
const fileInput=async(file:File)=>{if(file.size>20*1024*1024)throw Error('La imagen debe pesar menos de 20 MB.');const url=URL.createObjectURL(file);try{return await loadStudioImage(url)}finally{URL.revokeObjectURL(url)}};
const isAudio=(f:File)=>f.type.startsWith('audio/')||/\.(mp3|wav|m4a|ogg|aac|flac|webm)$/i.test(f.name);
const fmt=(n:number)=>n.toFixed(1)+' s';
const breathe=()=>new Promise<void>(resolve=>setTimeout(resolve,0));
export function Studio3D({players,active=true}:{players:string[][];active?:boolean}){
 const canvasRef=useRef<HTMLCanvasElement>(null),engine=useRef<Studio3DRenderer|null>(null),job=useRef<Job|null>(null),mounted=useRef(true),resultUrl=useRef(''),timeRef=useRef(0),frameId=useRef(0),renderingRef=useRef(false);
 const [ready,setReady]=useState(false),[error,setError]=useState(''),[status,setStatus]=useState('Cargando referencias oficiales…'),[slots,setSlots]=useState<Slot[]>(INITIAL),[portraits,setPortraits]=useState<Record<string,HTMLImageElement>>({});
 const [kits,setKits]=useState<Art[]>([]),[crest,setCrest]=useState<Art|null>(null),defaultArts=useRef<{kits:Art[];crest:Art}|null>(null);
 const [duration,setDuration]=useState(10),[format,setFormat]=useState<StudioFormat>('wide'),[quality,setQuality]=useState<StudioQuality>(1080),[fps,setFps]=useState<StudioFps>(30),[preference,setPreference]=useState<'auto'|'webm'>('auto');
 const [headline,setHeadline]=useState('NUEVO ESCUDO. NUEVAS EQUIPACIONES.'),[tagline,setTagline]=useState('UNA NUEVA ERA'),[accent,setAccent]=useState('#eac878'),[audioFile,setAudioFile]=useState<File|null>(null);
 const [playing,setPlaying]=useState(false),[time,setTime]=useState(0),[rendering,setRendering]=useState(false),[progress,setProgress]=useState(0),[result,setResult]=useState<ExportResult|null>(null);
 useEffect(()=>{if(!active){setPlaying(false);job.current?.cancel()}},[active]);
 const sizes=exportSize(format,quality),shot=shotAt(time,duration).shot,playersWithPortrait=players.filter(p=>!!portraitUrl(p));
 const visual=useMemo<StudioVisual|null>(()=>kits.length!==3||!crest?null:{shots:slots.map((s,i)=>{const player=players.find(p=>p[2]===s.dorsal);return{name:player?.[0]||['MANUEL','ADRIÁN','ELLIOT'][i],dorsal:s.dorsal,portrait:s.custom||portraits[s.dorsal]||null,kit:s.kit,set:s.set}}),kits:kits.map(k=>k.canvas),crest:crest.canvas,headline,tagline,duration,format,accent},[slots,players,portraits,kits,crest,headline,tagline,duration,format,accent]);
 const thumbnails=useMemo(()=>({kits:kits.map(k=>k.canvas.toDataURL('image/webp',.8)),crest:crest?.canvas.toDataURL('image/webp',.8)}),[kits,crest]);
 const customThumbs=useMemo(()=>slots.map(s=>s.custom?uploadedArt(s.custom,160).toDataURL('image/webp',.8):''),[slots]);
 const visualRef=useRef<StudioVisual|null>(null);visualRef.current=visual;
 // The studio is mounted only when its tab is opened; other Media Hub tools keep their prior behavior.
 useEffect(()=>{mounted.current=true;const c=canvasRef.current;if(!c)return;try{engine.current=new Studio3DRenderer(c);setReady(true)}catch(e){setError('El navegador no ha podido iniciar WebGL. Activa la aceleración por hardware o prueba Chrome/Edge. '+String(e));setStatus('Motor 3D no disponible.')}
 return()=>{mounted.current=false;cancelAnimationFrame(frameId.current);job.current?.cancel();if(resultUrl.current)URL.revokeObjectURL(resultUrl.current);engine.current?.destroy();engine.current=null;renderingRef.current=false};
 },[]);
 useEffect(()=>{let active=true;Promise.all([loadStudioImage(STUDIO_ASSETS.reference),loadStudioImage(STUDIO_ASSETS.crest)]).then(([image,logo])=>{if(!active)return;const art={kits:[0,1,2].map(i=>({canvas:exactKit(image,i),label:'Referencia FIFA original · ≈120 × 150 px'})),crest:{canvas:exactCrest(logo),label:'Escudo oficial 2025'}};defaultArts.current=art;setKits(art.kits);setCrest(art.crest);setStatus('Referencias oficiales preparadas. Ya puedes previsualizar.');}).catch(e=>{if(active)setError(String(e))});return()=>{active=false}},[]);
 useEffect(()=>{let active=true;const selected=slots.map(s=>players.find(p=>p[2]===s.dorsal)).filter((p):p is string[]=>!!p);Promise.all(selected.map(async p=>{const url=portraitUrl(p);if(!url)return null;try{return [p[2],await loadStudioImage(url)] as const}catch{return null}})).then(images=>{if(active)setPortraits(old=>({...old,...Object.fromEntries(images.filter((i):i is NonNullable<typeof i>=>i!==null))}))});return()=>{active=false}},[players,slots]);
 useEffect(()=>{if(!ready||!visual||!engine.current||renderingRef.current)return;try{engine.current.setVisual(visual);engine.current.render(timeRef.current)}catch(e){setError('Error preparando escena: '+String(e))}},[ready,slots,portraits,kits,crest,players]);
 useEffect(()=>{if(!ready||!visual||!engine.current||renderingRef.current)return;engine.current.updateText(visual);engine.current.render(timeRef.current)},[headline,tagline,duration,format,accent,ready,visual]);
 useEffect(()=>{if(!ready||renderingRef.current)return;try{const preview=exportSize(format,720);engine.current?.resize(preview.width,preview.height);engine.current?.render(timeRef.current)}catch(e){setError(String(e))}},[format,ready,rendering]);
 useEffect(()=>{if(!playing||rendering||!ready||!visual)return;let lastUpdate=0;const start=performance.now()-timeRef.current*1000;
 const tick=(now:number)=>{const t=Math.min(duration,(now-start)/1000);timeRef.current=t;engine.current?.render(t);if(now-lastUpdate>75||t>=duration){setTime(t);lastUpdate=now}if(t<duration)frameId.current=requestAnimationFrame(tick);else setPlaying(false)};frameId.current=requestAnimationFrame(tick);return()=>cancelAnimationFrame(frameId.current)},[playing,rendering,duration,ready]);
 const seek=(v:number)=>{const t=Math.max(0,Math.min(duration,v));timeRef.current=t;setTime(t);engine.current?.render(t)};
 const updateSlot=(i:number,patch:Partial<Slot>)=>setSlots(old=>old.map((s,j)=>j===i?{...s,...patch}:s));
 const changeImage=async(file:File|undefined,kind:'kit'|'crest'|'portrait',i=0)=>{
  if(!file)return;try{const im=await fileInput(file);if(kind==='portrait'){updateSlot(i,{custom:im})}else{const image=uploadedArt(im),art={canvas:image,label:file.name+' · '+im.naturalWidth+' × '+im.naturalHeight};if(kind==='kit')setKits(old=>old.map((k,j)=>j===i?art:k));else setCrest(art)}setError('');setStatus('Imagen actualizada.')}catch(e){setError(String(e))}
 };
 const resetArt=()=>{if(defaultArts.current){setKits(defaultArts.current.kits);setCrest(defaultArts.current.crest);setStatus('Referencias oficiales restauradas.')}}
 const reset=()=>{setPlaying(false);setSlots(INITIAL);setHeadline('NUEVO ESCUDO. NUEVAS EQUIPACIONES.');setTagline('UNA NUEVA ERA');setDuration(10);setFormat('wide');setQuality(1080);setFps(30);setPreference('auto');setAccent('#eac878');setAudioFile(null);resetArt();seek(0)};
 const previewPlay=()=>{if(playing){setPlaying(false);return}if(timeRef.current>=duration-.01)seek(0);setPlaying(true)};
 const exportVideo=async()=>{
  if(renderingRef.current||!visualRef.current||!engine.current||!canvasRef.current)return;
  if(typeof VideoEncoder==='undefined'||typeof VideoFrame==='undefined'){setError('El render fotograma a fotograma requiere WebCodecs. Abre el estudio en una versión reciente de Chrome o Edge, con HTTPS y aceleración por hardware.');return}
  renderingRef.current=true;setRendering(true);setPlaying(false);cancelAnimationFrame(frameId.current);setError('');setProgress(0);setStatus('Comprobando códecs y resolución…');
  const currentEngine=engine.current,currentVisual=visualRef.current,outputCanvas=canvasRef.current;
  let output:import('mediabunny').Output|null=null,audioContext:AudioContext|null=null,cancelled=false;
  job.current={cancel:()=>{cancelled=true;if(output&&['pending','started'].includes(output.state))void output.cancel().catch(()=>{});if(mounted.current)setStatus('Cancelando render…')}};
  try{
   const {Output,BufferTarget,Mp4OutputFormat,WebMOutputFormat,CanvasSource,AudioBufferSource,canEncodeVideo,canEncodeAudio}=await import('mediabunny');
   if(document.fonts?.ready)await document.fonts.ready;
   if(cancelled||!mounted.current)return;
   let audioBuffer:AudioBuffer|null=null;
   if(audioFile){
    try{
     audioContext=new AudioContext({sampleRate:48000});const decoded=await audioContext.decodeAudioData(await audioFile.arrayBuffer());
     const channels=Math.min(2,decoded.numberOfChannels),sampleRate=decoded.sampleRate,frames=Math.round(duration*sampleRate);
     audioBuffer=audioContext.createBuffer(channels,frames,sampleRate);
     for(let i=0;i<channels;i++){const source=decoded.getChannelData(i),dest=audioBuffer.getChannelData(i),n=Math.min(dest.length,source.length);dest.set(source.subarray(0,n));const fade=Math.min(n,Math.round(.12*sampleRate));for(let j=0;j<fade;j++)dest[n-fade+j]*=(1-j/Math.max(1,fade-1))*.88;}
     await audioContext.close();audioContext=null;
    }catch(e){throw Error('No se pudo leer el audio. Prueba un WAV o MP3. '+String(e))}
   }
   if(cancelled||!mounted.current)return;
   const bitrate=targetBitrate(quality,fps);
   let codec:import('mediabunny').VideoCodec|null=null,audioCodec:import('mediabunny').AudioCodec|null=null;
   for(const candidate of codecOrder(preference)){
    const audioCandidate=candidate==='avc'?'aac':'opus';
    if(!await canEncodeVideo(candidate,{width:sizes.width,height:sizes.height,bitrate,frameRate:fps}))continue;
    if(audioBuffer&&!await canEncodeAudio(audioCandidate,{sampleRate:audioBuffer.sampleRate,numberOfChannels:audioBuffer.numberOfChannels,bitrate:192000}))continue;
    codec=candidate;audioCodec=audioBuffer?audioCandidate:null;break;
   }
   if(!codec)throw Error('El dispositivo no puede codificar esta resolución, formato y audio. Prueba 1080p a 30 fps o selecciona WebM.');
   if(cancelled||!mounted.current)return;
   const isMp4=codec==='avc',ext=isMp4?'mp4':'webm',target=new BufferTarget();
   output=new Output({format:isMp4?new Mp4OutputFormat({fastStart:'in-memory'}):new WebMOutputFormat(),target});
   currentEngine.resize(sizes.width,sizes.height);currentEngine.updateText(currentVisual);currentEngine.render(0);
   const videoSource=new CanvasSource(outputCanvas,{codec,bitrate,keyFrameInterval:2});
   output.addVideoTrack(videoSource,{frameRate:fps});
   const audioSource=audioBuffer&&audioCodec?new AudioBufferSource({codec:audioCodec,bitrate:192000}):null;
   if(audioSource)output.addAudioTrack(audioSource);
   await output.start();
   if(cancelled||!mounted.current){await output.cancel();return}
   // Timestamp every rendered frame explicitly. Slow hardware takes longer, never drops frames to keep up.
   let audioFailure:unknown=null;
   const audioTask=audioSource&&audioBuffer?audioSource.add(audioBuffer).then(()=>audioSource.close()).catch(e=>{audioFailure=e}):Promise.resolve();
   const count=duration*fps;
   setStatus('Renderizando '+count+' fotogramas · '+sizes.width+' × '+sizes.height+' · '+(isMp4?'H.264 / MP4':'WebM')+'.');
   for(let i=0;i<count;i++){
    if(cancelled||!mounted.current)break;
    const t=i/fps;currentEngine.render(t);await videoSource.add(t,1/fps);
    if(i%Math.max(1,Math.floor(fps/4))===0||i===count-1){timeRef.current=t;setTime(t);setProgress((i+1)/count*.95);setStatus('Fotograma '+(i+1)+' de '+count+' · '+sizes.width+' × '+sizes.height);await breathe()}
   }
   if(cancelled||!mounted.current){if(output.state!=='canceled')await output.cancel();return}
   if(audioSource){setStatus('Finalizando audio…');await audioTask;if(audioFailure)throw audioFailure;}
   videoSource.close();setStatus('Finalizando archivo…');await output.finalize();
   if(cancelled||!mounted.current)return;
   if(!target.buffer||target.buffer.byteLength<1000)throw Error('No se ha producido un vídeo válido.');
   const blob=new Blob([target.buffer],{type:isMp4?'video/mp4':'video/webm'});
   if(resultUrl.current)URL.revokeObjectURL(resultUrl.current);const url=URL.createObjectURL(blob);resultUrl.current=url;
   setResult({url,name:'Los_Intocables_Studio_3D_'+quality+'p_'+fps+'fps.'+ext,size:blob.size,type:blob.type});setProgress(1);setTime(duration);timeRef.current=duration;
   setStatus('Vídeo terminado · '+duration+' s · '+count+' fotogramas · '+(blob.size/1048576).toFixed(1)+' MB · '+ext.toUpperCase());
  }catch(e){if(output&&['pending','started'].includes(output.state))await output.cancel().catch(()=>{});if(mounted.current&&!cancelled){setError(String(e));setStatus('No se pudo completar la exportación.');}}
  finally{
   if(audioContext)void audioContext.close().catch(()=>{});job.current=null;renderingRef.current=false;if(mounted.current){setRendering(false);if(cancelled)setStatus('Exportación cancelada.');try{const p=exportSize(format,720);currentEngine.resize(p.width,p.height);currentEngine.render(timeRef.current)}catch{}}
  }
 };

 const chooseAudio=(file:File|undefined)=>{if(!file)return;if(!isAudio(file)||file.size>50*1024*1024){setError('Selecciona un archivo de audio de hasta 50 MB.');return}setAudioFile(file);setError('')};
 const missing=visual?.shots.some(s=>!s.portrait);
 return <section className="li-studio3d">
  <header className="li-s3d-header"><div><div className="li-s3d-brand"><Clapperboard size={18}/> LOS INTOCABLES FC</div><h2>Estudio de vídeo 3D</h2><p>Anima las referencias de tu plantilla y las camisetas en escenarios 3D. Exporta en alta resolución desde tu ordenador.</p></div><button className="li-s3d-action li-s3d-ghost" onClick={reset} disabled={rendering}><RotateCcw size={17}/> Restablecer</button></header>
  <div className="li-s3d-workspace">
   <div className="li-s3d-preview">
    <div className="li-s3d-monitor"><div className="li-s3d-monitorbar"><span><Monitor size={15}/> VISTA PREVIA 3D</span><span>{format==='wide'?'16:9':format==='vertical'?'9:16':'1:1'} · {fmt(duration)}</span></div><div className={'li-s3d-stage format-'+format}><canvas ref={canvasRef} aria-label="Previsualización del vídeo en 3D"/>{!ready&&<div className="li-s3d-empty"><Video size={28}/><strong>Motor 3D</strong><small>{error?'No disponible':'Inicializando…'}</small></div>}</div><div className="li-s3d-transport"><button type="button" className="li-s3d-icon" aria-label={playing?'Pausar':'Reproducir'} onClick={previewPlay} disabled={!ready||!visual||rendering}>{playing?<Pause size={18}/>:<Play size={18}/>}</button><span>{fmt(time)}</span><input aria-label="Posición de la reproducción" type="range" min={0} max={duration} step={.01} value={Math.min(time,duration)} onChange={e=>{setPlaying(false);seek(+e.target.value)}} disabled={rendering||!ready}/><span>{fmt(duration)}</span></div></div>
    <div className="li-s3d-timeline" aria-label="Escenas del vídeo">{[0,1,2,3].map(i=><button type="button" key={i} aria-pressed={shot===i} disabled={rendering} onClick={()=>{setPlaying(false);seek(i*duration/4)}}><span>{(i*duration/4).toFixed(1)}–{((i+1)*duration/4).toFixed(1)} s</span><strong>{i===3?'Presentación final':visual?.shots[i].name||'Jugador '+(i+1)}</strong><small>{i===3?'Tres equipaciones':KIT_NAMES[slots[i].kit]}</small></button>)}</div>
    {missing&&<p className="li-s3d-notice">Alguna referencia de jugador no está disponible. Selecciona un retrato oficial o sube una fotografía para mantener su identidad.</p>}
    <div className="li-s3d-export"><div className="li-s3d-export-title"><Film size={20}/><div><h3>Exportar vídeo</h3><span>{sizes.width} × {sizes.height} · {fps} fps · {duration} s</span></div></div><div className="li-s3d-export-options"><label>Resolución<select aria-label="Resolución de exportación" value={quality} disabled={rendering} onChange={e=>setQuality(+e.target.value as StudioQuality)}>{[720,1080,1440,2160].map(q=><option key={q} value={q}>{q===2160?'4K (2160p)':q+'p'+(q===1080?' Full HD':'')}</option>)}</select></label><label>Fotogramas/s<select aria-label="Fotogramas por segundo" value={fps} disabled={rendering} onChange={e=>setFps(+e.target.value as StudioFps)}>{[24,30,60].map(f=><option key={f}>{f}</option>)}</select></label><label>Archivo<select value={preference} disabled={rendering} onChange={e=>setPreference(e.target.value as 'auto'|'webm')}><option value="auto">MP4 H.264 si compatible</option><option value="webm">WebM</option></select></label></div><p className="li-s3d-fine">Render fotograma a fotograma: mantiene la duración, resolución y fps seleccionados. 4K puede tardar varios minutos. MP4 usa H.264; si no está disponible, se emplea WebM. Los retratos se animan como paneles 3D, no se generan expresiones faciales.</p><div className="li-s3d-export-actions"><button type="button" className="li-s3d-action li-s3d-primary" onClick={()=>void exportVideo()} disabled={!ready||!visual||rendering}><Video size={18}/>{rendering?'Renderizando…':'Renderizar vídeo'}</button>{rendering&&<button type="button" className="li-s3d-action li-s3d-ghost" onClick={()=>job.current?.cancel()}><X size={17}/> Cancelar</button>}</div>{rendering&&<div className="li-s3d-progress" role="progressbar" aria-valuenow={Math.round(progress*100)} aria-valuemin={0} aria-valuemax={100}><span style={{width:(progress*100)+'%'}}/></div>}<p role="status" className="li-s3d-status">{status}</p>{error&&<p role="alert" className="li-s3d-error">{error}</p>}{result&&<div className="li-s3d-result"><video src={result.url} controls playsInline preload="metadata"/><a className="li-s3d-action li-s3d-primary" href={result.url} download={result.name}><Download size={18}/> Descargar vídeo · {(result.size/1048576).toFixed(1)} MB</a></div>}</div>
   </div>
   <div className="li-s3d-inspector">
    <fieldset disabled={rendering}><legend><Settings2 size={17}/> Proyecto</legend><div className="li-s3d-fields"><label>Formato<select aria-label="Formato del vídeo" value={format} onChange={e=>setFormat(e.target.value as StudioFormat)}><option value="wide">Horizontal · X 16:9</option><option value="vertical">Vertical · 9:16</option><option value="square">Cuadrado · 1:1</option></select></label><label>Duración<select value={duration} onChange={e=>{setPlaying(false);setDuration(+e.target.value);seek(0)}}>{[10,15,20,30].map(v=><option key={v} value={v}>{v} segundos</option>)}</select></label><label className="li-s3d-span">Titular final<input maxLength={70} value={headline} onChange={e=>setHeadline(e.target.value)}/></label><label className="li-s3d-span">Eslogan<input maxLength={45} value={tagline} onChange={e=>setTagline(e.target.value)}/></label><label className="li-s3d-span">Color de acento<input type="color" value={accent} onChange={e=>setAccent(e.target.value)}/></label></div></fieldset>
    <fieldset disabled={rendering}><legend><Sparkles size={17}/> Escenas y jugadores</legend>{slots.map((s,i)=>{const p=players.find(p=>p[2]===s.dorsal),pic=customThumbs[i]||portraitUrl(p);return <div className="li-s3d-slot" key={i}><div className="li-s3d-slot-head">{pic?<img src={pic} alt="" onLoad={e=>{e.currentTarget.style.visibility='visible'}} onError={e=>{e.currentTarget.style.visibility='hidden'}}/>:<div className="li-s3d-unknown">?</div>}<div><strong>Escena {i+1}</strong><small>{p?.[0]||'Jugador'} · {fmt(duration/4)}</small></div></div><label>Jugador<select value={s.dorsal} onChange={e=>updateSlot(i,{dorsal:e.target.value,custom:null})}>{!playersWithPortrait.some(p=>p[2]===s.dorsal)&&<option value={s.dorsal}>Sin retrato seleccionado</option>}{playersWithPortrait.map(p=><option key={p[2]} value={p[2]}>{p[0]} · #{p[2]}</option>)}</select></label><div className="li-s3d-fields"><label>Camiseta<select value={s.kit} onChange={e=>updateSlot(i,{kit:+e.target.value})}>{KIT_NAMES.map((n,k)=><option value={k} key={n}>{n}</option>)}</select></label><label>Escenario<select value={s.set} onChange={e=>updateSlot(i,{set:e.target.value as StudioSet})}>{Object.entries(SET_NAMES).map(([v,n])=><option value={v} key={v}>{n}</option>)}</select></label></div><label className="li-s3d-upload"><ImagePlus size={15}/> Cambiar retrato<input type="file" accept="image/*" onChange={e=>{void changeImage(e.target.files?.[0],'portrait',i);e.target.value=''}}/></label>{s.custom&&<button type="button" className="li-s3d-mini" onClick={()=>updateSlot(i,{custom:null})}>Usar retrato oficial</button>}</div>})}</fieldset>
    <fieldset disabled={rendering}><legend><ImagePlus size={17}/> Referencias de equipaciones</legend><p className="li-s3d-fine">Los patrones se toman directamente de la captura original. Para más nitidez sube una foto frontal HD o un PNG con fondo transparente de cada camiseta.</p>{KIT_NAMES.map((n,i)=><div className="li-s3d-art" key={n}><div className="li-s3d-art-thumb">{kits[i]&&<img src={thumbnails.kits[i]} alt={n}/>}</div><div><strong>{n}</strong><small>{kits[i]?.label||'Cargando…'}</small><label className="li-s3d-upload"><Upload size={14}/> Sustituir imagen<input type="file" accept="image/*" onChange={e=>{void changeImage(e.target.files?.[0],'kit',i);e.target.value=''}}/></label></div></div>)}<div className="li-s3d-art"><div className="li-s3d-art-thumb">{crest&&<img src={thumbnails.crest} alt="Escudo de 2025"/>}</div><div><strong>Escudo oficial</strong><small>{crest?.label||'Cargando…'}</small><label className="li-s3d-upload"><Upload size={14}/> Cambiar escudo<input type="file" accept="image/*" onChange={e=>{void changeImage(e.target.files?.[0],'crest');e.target.value=''}}/></label></div></div><button type="button" className="li-s3d-mini" onClick={resetArt} disabled={!defaultArts.current}>Restaurar originales</button></fieldset>
    <fieldset disabled={rendering}><legend><Music2 size={17}/> Audio</legend><p className="li-s3d-fine">Añade una pista propia. Sin pista, el vídeo se exportará sin sonido.</p><label className="li-s3d-upload"><Upload size={14}/> {audioFile?'Cambiar pista':'Subir MP3 o WAV'}<input type="file" accept="audio/*,.wav,.mp3,.m4a" onChange={e=>{chooseAudio(e.target.files?.[0]);e.target.value=''}}/></label>{audioFile&&<div className="li-s3d-audio-file"><span>{audioFile.name}</span><button type="button" className="li-s3d-mini" onClick={()=>setAudioFile(null)}>Quitar</button></div>}</fieldset>
   </div>
  </div>
 </section>
}
