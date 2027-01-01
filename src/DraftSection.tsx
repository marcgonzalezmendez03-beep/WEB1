import {ArrowUpRight,MonitorPlay,Maximize2} from 'lucide-react';
export function DraftSection(){
 return <section aria-label="Draft Los Intocables FC"><header className="nf-draft-top"><div><h1>Draft Arena</h1><p>Inscripciones, selecciones, estadísticas y perfiles</p></div><div className="nf-draft-launch"><a href="/draft/obs" target="_blank" rel="noreferrer"><MonitorPlay size={15}/> Vista OBS</a><a href="/draft/app#draft" target="_blank" rel="noreferrer"><Maximize2 size={15}/> Pantalla completa</a><a href="/draft/original" target="_blank" rel="noreferrer">Draft original <ArrowUpRight size={14}/></a></div></header><iframe className="nf-draft-frame" title="Draft Arena de Los Intocables FC" src="/draft/app#draft" allow="clipboard-write; fullscreen" allowFullScreen/></section>;
}
