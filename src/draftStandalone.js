import React from 'react';
import {createRoot} from 'react-dom/client';
import {DraftSection} from './DraftSection';
import {mountDraft} from './draftArena';
const host=document.querySelector('#draft-standalone');
if(host){
 if(/\/obs\/?$/.test(location.pathname)){mountDraft(host,{standalone:true})}
 else{host.style.padding='clamp(12px,3vw,36px)';createRoot(host).render(React.createElement(React.Fragment,null,
  React.createElement('nav',{ 'aria-label':'Navegación del club',style:{display:'flex',flexWrap:'wrap',gap:'12px',alignItems:'center',marginBottom:'16px'}},
   ...[['/','Inicio'],['/?page=draft','Draft'],['/?page=relampagos','Relámpagos'],['/perfil','Mi perfil']].map(([href,label])=>React.createElement('a',{key:href,href,style:{color:'#ebd5a5',fontWeight:650,padding:'8px 10px',border:'1px solid #e7c78042',borderRadius:'8px',textDecoration:'none'}},label))),
  React.createElement(DraftSection,{demo:location.pathname.startsWith('/draft/demo'),visitor:new URLSearchParams(location.search).get('vista')==='visitante'})))}
}
