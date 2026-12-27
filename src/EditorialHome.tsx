import {useEffect, useState} from 'react';
import {ArrowDownRight, ArrowRight, ChevronLeft, ChevronRight} from 'lucide-react';
import {portraitUrl} from './playerPortraits';

type Article = {id:string;title:string;summary:string;published_at:string;image_url:string};
type HeroProps={players:string[][];playerIndex:number;setPlayerIndex:(index:number)=>void;crest:string;onSquad:()=>void;onMatches:()=>void};

export function ClubCover({players,playerIndex,setPlayerIndex,crest,onSquad,onMatches}:HeroProps){
 const current=players.length?players[playerIndex%players.length]:undefined;
 const featured=players.find(p=>p[2]==='11'&&portraitUrl(p))||players.find(p=>portraitUrl(p));
 const [photoError,setPhotoError]=useState(false);
 const featurePhoto=portraitUrl(featured);
 useEffect(()=>setPhotoError(false),[featurePhoto]);
 const move=(step:number)=>{if(players.length)setPlayerIndex((playerIndex+step+players.length)%players.length)};
 return <div className="li-cover">
   <section className="li-hero" aria-label="Los Intocables FC">
    <img className="li-hero-crest" src={crest} alt="" aria-hidden="true"/>
    <div className="li-hero-top"><span>CLUBES PRO · FC 27</span><span>DESDE 2025</span></div>
    <div className="li-type"><h1 className="li-wordmark">LOS<br/>INTOCABLES<span>.</span></h1></div>
    {featurePhoto&&!photoError&&<img className="li-hero-photo" src={featurePhoto} alt={featured?.[0]||'Jugador de la plantilla'} onError={()=>setPhotoError(true)}/>}
    <div className="li-type li-type-front" aria-hidden="true"><div className="li-wordmark">LOS<br/>INTOCABLES<span>.</span></div></div>
    <div className="li-hero-bottom"><div><p>El club. El equipo. Nuestra historia.</p><button className="li-primary" onClick={onMatches}>Ver partidos <ArrowRight size={19}/></button></div>{featurePhoto&&!photoError&&featured&&<span className="li-featured-name">#{featured[2]} / {featured[0]}</span>}</div>
   </section>
   <section className="li-squad">
    <div className="li-squad-title"><h2>Conoce a nuestra plantilla</h2><ArrowDownRight size={25} aria-hidden="true"/></div>
    {current?<><div className="li-squad-stage">
     <span className="li-dorsal" aria-hidden="true">{current[2]}</span>
     {portraitUrl(current)?<img key={portraitUrl(current)} src={portraitUrl(current)} alt={current[0]} onError={e=>{e.currentTarget.style.visibility='hidden'}}/>:<img className="li-squad-crest" src={crest} alt="Retrato pendiente"/>}
     <div className="li-squad-arrows"><button aria-label="Jugador anterior" onClick={()=>move(-1)}><ChevronLeft size={22}/></button><button aria-label="Jugador siguiente" onClick={()=>move(1)}><ChevronRight size={22}/></button></div>
    </div><div className="li-squad-name" aria-live="polite"><span>{current[1]} · DORSAL {current[2]}</span><h3>{current[0]}</h3></div></>:<p>Plantilla no disponible.</p>}
    <button className="li-squad-link" onClick={onSquad}>Ver plantilla completa <ArrowRight size={18}/></button>
   </section>
 </div>
}

function NewsStory({article,lead=false}:{article:Article;lead?:boolean}){
 const [expanded,setExpanded]=useState(false);
 const date=new Intl.DateTimeFormat('es-ES',{dateStyle:'long',timeZone:'Europe/Madrid'}).format(new Date(article.published_at));
 return <article className={'li-story'+(lead?' li-story-lead':'')+(expanded?' li-story-expanded':'')}>
   <button className="li-story-photo" aria-expanded={expanded} aria-controls={'story-'+article.id} onClick={()=>setExpanded(v=>!v)} aria-label={(expanded?'Ocultar resumen de ':'Leer ')+article.title}>
    <img src={article.image_url} alt={article.title} loading="lazy"/>
    <span className="li-story-shade"/>
    <span className="li-story-arrow"><ArrowDownRight size={26}/></span>
   </button>
   <div className="li-story-text"><time dateTime={article.published_at}>{date}</time><h3><button aria-expanded={expanded} aria-controls={'story-'+article.id} onClick={()=>setExpanded(v=>!v)}>{article.title}</button></h3>
   <div className="li-story-summary" id={'story-'+article.id} aria-hidden={!expanded}><div><p>{article.summary}</p></div></div>
   <button className="li-read" aria-expanded={expanded} aria-controls={'story-'+article.id} onClick={()=>setExpanded(v=>!v)}>{expanded?'Cerrar resumen':'Leer noticia'} <ArrowRight size={16}/></button></div>
 </article>
}

export function EditorialNews({admin=false}:{admin?:boolean}){
 const [articles,setArticles]=useState<Article[]>([]);
 const [state,setState]=useState<'loading'|'ready'|'error'>('loading');
 const [all,setAll]=useState(false);
 const [revision,setRevision]=useState(0);
 useEffect(()=>{
  const controller=new AbortController();
  setState('loading');
  fetch('/api/news',{signal:controller.signal,cache:'no-store'}).then(r=>{if(!r.ok)throw Error('Noticias no disponibles');return r.json()}).then(data=>{if(!Array.isArray(data.news))throw Error('Respuesta inválida');setArticles(data.news);setState('ready')}).catch(()=>{if(!controller.signal.aborted)setState('error')});
  return()=>controller.abort();
 },[revision]);
 const stories=all?articles:articles.slice(0,3);
 return <section className="li-news" id="noticias" aria-labelledby="li-news-heading">
  <header className="li-section-heading"><h2 id="li-news-heading">Actualidad del club<span>.</span></h2>{admin&&<a href="/admin/news">Gestionar noticias <ArrowRight size={17}/></a>}</header>
  {state==='loading'?<p role="status">Cargando actualidad…</p>:state==='error'?<div className="li-news-empty"><p>No se han podido cargar las noticias.</p><button className="li-read" onClick={()=>setRevision(n=>n+1)}>Reintentar</button></div>:articles.length?<><div className={'li-news-grid li-news-count-'+Math.min(stories.length,3)}>{stories.map((article,i)=><NewsStory key={article.id} article={article} lead={i===0}/>)}</div>{articles.length>3&&<button className="li-read" onClick={()=>setAll(v=>!v)}>{all?'Ver menos':'Todas las noticias'} <ArrowRight size={18}/></button>}</>:<div className="li-news-empty"><p>Las próximas noticias oficiales del club aparecerán aquí.</p></div>}
  <div className="li-news-social"><a href="https://x.com/LosIntocablesFC" target="_blank" rel="noopener noreferrer">Los Intocables en X ↗</a><a href="https://x.com/AFJSpain" target="_blank" rel="noopener noreferrer">AFJ España ↗</a><a href="https://x.com/VPG_Spain" target="_blank" rel="noopener noreferrer">VPG España ↗</a></div>
 </section>
}
