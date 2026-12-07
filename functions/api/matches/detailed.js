import {onRequestGet as archive} from '../stats-archive.js';
export async function onRequestGet(context) {
 const result=await archive(context);
 return new Response(result.body,{status:result.status,headers:{'Content-Type':'application/json','Cache-Control':'no-store, max-age=0','X-Match-Source':'render-and-d1'}});
}
