// Cloudflare Pages edge gateway. Keep the existing backend until its data can
// be migrated safely. Only explicitly public GET responses are stored.
import history from "../data/match_history.json";
import vpg from "../data/vpg.json";
import bronze from "../data/bronze.json";

const ORIGIN = "https://los-intocables.onrender.com";
const MAX_AGE = 300_000;
const PUBLIC = new Set(["/api/competitions","/api/competitions/afj","/api/competitions/vpg","/api/competitions/bronze","/api/matches","/api/matches/detailed","/api/roster"]);
const roster = [['ADRIAN','POR','1'],['GERARD','POR','20'],['ADRIAN','DFC','14'],['ISMAEL','DFC','4'],['PARRITA','DFC','5'],['LITO','DFC','24'],['JONATHAN','CAD','23'],['JACK','CAD','99'],['PENSUKU','CAI','19'],['MANUEL','CAR','18'],['LOREN','MC','29'],['MARC','MC','21'],['ELLIOT','MCO','11'],['BRIAN','EI','10'],['ERIC','DC','12']];
const leagues={vpg:"VPG 5ª División",afj:"AFJ 4ª División",bronze:"Bronze Zero",friendly:"Amistosos"};
const competition=(id,name,source,data)=>({id,name,source,status:data?"ok":"unavailable",standings:data?.standings||[],matches:data?.matches||[],updated_at:data?.verified_at||null,message:"Última copia disponible"});
const competitions=[competition("afj","AFJ · 4ª División","259",null),competition("vpg","VPG · 5ª División C","294",vpg),competition("bronze","VPG · Bronze Zero","301",bronze)];
function baseline(path){
 if(path==="/api/competitions")return {competitions};
 if(path.startsWith("/api/competitions/"))return competitions.find(c=>c.id===path.split("/").pop());
 if(path==="/api/roster")return {players:roster,roster_schema:2};
 if(path==="/api/matches/detailed")return {leagues,matches:history,history_count:history.length,archive_count:history.length};
 if(path==="/api/matches")return {leagues,matches:history.filter(m=>m.league).map(({details,...m})=>m)};
 return null;
}
function json(value,mode,at){
 if(Array.isArray(value?.players)&&value.roster_schema!==2)value={...value,players:value.players.filter(p=>!(["SAUL","SAÚL"].includes(String(p[0]).trim().toUpperCase())&&String(p[2])==="33"))};
 return Response.json(value,{headers:{"Cache-Control":"no-store","X-Club-Data":mode,"X-Club-Updated":String(at||""),"X-Content-Type-Options":"nosniff"}});
}
function valid(path,value){
 if(!value||typeof value!=="object")return false;
 if(path==="/api/competitions")return Array.isArray(value.competitions);
 if(path.startsWith("/api/competitions/"))return Array.isArray(value.standings);
 if(path==="/api/roster")return Array.isArray(value.players);
 return Array.isArray(value.matches);
}
async function saved(env,key,cache,cacheKey){
 try{
   if(env.CLUB_DB){const row=await env.CLUB_DB.prepare("SELECT payload, updated_at FROM public_snapshots WHERE path=?").bind(key).first();if(row)return {payload:JSON.parse(row.payload),at:Number(row.updated_at)};}
 }catch(e){console.warn("D1 read",String(e));}
 try{const response=await cache.match(cacheKey);if(response)return {payload:await response.json(),at:Number(response.headers.get("X-Club-Updated"))};}catch{}
 return null;
}
async function save(env,key,cache,cacheKey,payload,at){
 const body=JSON.stringify(payload);
 if(body.length>800000)return;
 try{await cache.put(cacheKey,new Response(body,{headers:{"Content-Type":"application/json","Cache-Control":"public,max-age=86400","X-Club-Updated":String(at)}}));}catch{}
 try{if(env.CLUB_DB)await env.CLUB_DB.prepare("INSERT INTO public_snapshots(path,payload,updated_at) VALUES(?,?,?) ON CONFLICT(path) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at WHERE excluded.updated_at>=public_snapshots.updated_at").bind(key,body,at).run();}catch(e){console.warn("D1 write",String(e));}
}
async function getPublic(path,request,env,context){
 const cache=caches.default;
 const cacheKey=new Request(new URL("/__club_cache"+(path==="/api/roster"?"/v2":"")+path,request.url).href);
 const prior=await saved(env,path,cache,cacheKey);
 if(prior&&valid(path,prior.payload)&&Date.now()-prior.at<(path==="/api/roster"?15000:MAX_AGE))return json(prior.payload,"cache",prior.at);
 async function refresh(){
  const response=await fetch(ORIGIN+path,{headers:{Accept:"application/json"},redirect:"error",signal:AbortSignal.timeout(45000)});
  if(!response.ok)throw Error("Origin HTTP "+response.status);
  const payload=await response.json();
  if(!valid(path,payload))throw Error("Invalid origin response");
  // Never replace a populated archive/standings with an empty origin response.
  if(path.includes("/matches")&&payload.matches.length===0)throw Error("Empty match feed");
  if(path==="/api/competitions"&&prior?.payload?.competitions){
    payload.competitions=payload.competitions.map(c=>!c.standings?.length?(prior.payload.competitions.find(p=>p.id===c.id&&p.standings?.length)||c):c);
  }
  const at=Date.now();
  await save(env,path,cache,cacheKey,payload,at);
  return {payload,at};
 }
 const pending=refresh().catch(()=>null);
 // Let slow origin wake up without blocking the public UI.
 context.waitUntil(pending);
 if(prior&&valid(path,prior.payload))return json(prior.payload,"stale",prior.at);
 const result=await Promise.race([pending,new Promise(resolve=>setTimeout(()=>resolve(null),1800))]);
 if(result)return json(result.payload,"live",result.at);
 const fallback=baseline(path);
 return json(fallback,"archive",null);
}
async function proxy(request){
 const incoming=new URL(request.url);
 const target=new URL(incoming.pathname+incoming.search,ORIGIN);
 const headers=new Headers(request.headers);
 headers.delete("host");headers.delete("cf-connecting-ip");headers.delete("cf-access-jwt-assertion");headers.delete("x-forwarded-host");headers.delete("x-forwarded-proto");
 // No forwarding to a user-selected host; origin redirects remain manual.
 try{
  const result=await fetch(target,{method:request.method,headers,body:["GET","HEAD"].includes(request.method)?undefined:request.body,redirect:"manual",signal:AbortSignal.timeout(60000)});
  const out=new Headers(result.headers);
  const location=out.get("location");
  if(location){const dest=new URL(location,ORIGIN);if(dest.origin===ORIGIN)out.set("location",dest.pathname+dest.search+dest.hash);}
  out.delete("content-length");out.set("Cache-Control","private, no-store");
  return new Response(result.body,{status:result.status,headers:out});
 }catch{
  if(incoming.pathname.startsWith("/api/"))return Response.json({detail:"El servidor original no está disponible. Inténtalo de nuevo."},{status:503,headers:{"Cache-Control":"no-store"}});
  return new Response('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Servicio temporalmente no disponible</title><body style="background:#111;color:#fff;font:18px system-ui;padding:32px"><h1>Servicio temporalmente no disponible</h1><p>El servidor de cuentas se está iniciando. Vuelve a intentarlo.</p><a style="color:#e8c67d" href="/">Volver al club</a></body>',{status:503,headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}});
 }
}
export async function onRequest(context){
 const {request,env}=context;const path=new URL(request.url).pathname;
 if(path==="/api/edge/status")return json({mode:"hybrid",origin:ORIGIN,persistent_cache:!!env.CLUB_DB},"edge",Date.now());
 if(request.method==="GET"&&PUBLIC.has(path))return getPublic(path,request,env,context);
 if(/^\/(api(?:\/|$)|admin(?:\/|$)|login\/?$|logout\/?$|register\/?$)/.test(path)){
   const response=await proxy(request);
   if(request.method==="POST"&&/^\/admin\/roster\/(add|edit|remove)$/.test(path)&&response.status===303){
     const key=new Request(new URL("/__club_cache/v2/api/roster",request.url).href);
     try{await caches.default.delete(key)}catch{}
     try{if(env.CLUB_DB)await env.CLUB_DB.prepare("DELETE FROM public_snapshots WHERE path=?").bind("/api/roster").run()}catch{}
   }
   return response;
 }
 return context.next();
}
