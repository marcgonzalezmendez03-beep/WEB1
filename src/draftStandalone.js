import React from 'react';
import {createRoot} from 'react-dom/client';
import {DraftSection} from './DraftSection';
import {mountDraft} from './draftArena';
const host=document.querySelector('#draft-standalone');
if(host){
 if(/\/obs\/?$/.test(location.pathname)){mountDraft(host,{standalone:true})}
 else{host.style.padding='clamp(12px,3vw,36px)';createRoot(host).render(React.createElement(DraftSection,{demo:location.pathname.startsWith('/draft/demo'),visitor:new URLSearchParams(location.search).get('vista')==='visitante'}))}
}
