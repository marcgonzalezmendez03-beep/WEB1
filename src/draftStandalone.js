import {mountDraft} from './draftArena';
const host=document.querySelector('#draft-standalone');
if(host)mountDraft(host,{standalone:true});
