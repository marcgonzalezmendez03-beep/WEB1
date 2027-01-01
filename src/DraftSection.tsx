import {useEffect,useRef} from 'react';
import {MonitorPlay} from 'lucide-react';
import {mountDraft} from './draftArena';

/** Native Draft panel: no iframe, no remote page, no parallel data store. */
export function DraftSection(){
 const hostRef=useRef<HTMLDivElement>(null);
 useEffect(()=>{const host=hostRef.current;if(!host)return;return mountDraft(host)},[]);
 return <section aria-label="Draft Los Intocables FC"><header className="nf-draft-top"><div><h1>Draft Arena</h1><p>Inscripciones, selecciones, estadísticas y perfiles</p></div><div className="nf-draft-launch"><a href="/draft/obs" target="_blank" rel="noreferrer"><MonitorPlay size={15}/> Vista OBS</a></div></header><div className="nf-draft-native" ref={hostRef} data-draft-native="true"/></section>;
}
