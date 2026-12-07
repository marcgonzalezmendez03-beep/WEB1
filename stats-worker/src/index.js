const CLUB="5360";
const EA_BASE="https://proclubs.ea.com/api/fc/";
const PLATFORM="common-gen5";
const TYPES=["leagueMatch","friendlyMatch","playoffMatch"];
async function sync(env){
 await env.DB.prepare("CREATE TABLE IF NOT EXISTS ea_matches (id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated TEXT NOT NULL)").run();
 const report=[];
 await env.DB.prepare("CREATE TABLE IF NOT EXISTS sync_status (id INTEGER PRIMARY KEY, payload TEXT)").run();
 const prior=await env.DB.prepare("SELECT payload FROM sync_status WHERE id=1").first();
 if(prior){const s=JSON.parse(prior.payload);if(s.retryAfter && Date.parse(s.retryAfter)>Date.now())return s.report;}
 let retryAfter=null;
 for(const type of TYPES){
 try{
 const u=new URL("clubs/matches",EA_BASE);
 for(const [k,v] of Object.entries({platform:PLATFORM,clubIds:CLUB,matchType:type,maxResultCount:"10"}))u.searchParams.set(k,v);
 const res=await fetch(u,{headers:{Accept:"application/json","Accept-Language":"en-US,en;q=0.9","User-Agent":"LosIntocablesStats/1.0"}});
 if(!res.ok){ if(res.status===403 || res.status===429){retryAfter=new Date(Date.now()+60*60*1000).toISOString();report.push({type,error:"EA HTTP "+res.status,action:"Access refused; verify permitted API access",endpoint:u.origin+u.pathname});break;} throw Error("EA HTTP "+res.status); }
 const rows=await res.json();
 if(!Array.isArray(rows))throw Error("Unexpected EA response");
 let saved=0;
 for(const m of rows){
 if(!m.matchId || !m.clubs?.[CLUB])continue;
 const id=String(m.matchId);
 const old=await env.DB.prepare("SELECT payload FROM ea_matches WHERE id=?").bind(id).first();
 if(old){const previous=JSON.parse(old.payload);if(Object.keys(previous.players?.[CLUB]||{}).length>Object.keys(m.players?.[CLUB]||{}).length)continue;}
 await env.DB.prepare("INSERT INTO ea_matches VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,updated=excluded.updated").bind(id,JSON.stringify(m),new Date().toISOString()).run();saved++;
 }
 report.push({type,saved});
 }catch(e){report.push({type,error:String(e)});}
 }
 await env.DB.prepare("CREATE TABLE IF NOT EXISTS sync_status (id INTEGER PRIMARY KEY, payload TEXT)").run();
 await env.DB.prepare("INSERT OR REPLACE INTO sync_status VALUES (1,?)").bind(JSON.stringify({at:new Date().toISOString(),source:EA_BASE,clubId:CLUB,platform:PLATFORM,retryAfter,report})).run();
 return report;
}
export default {
 async scheduled(event,env,ctx){ctx.waitUntil(sync(env).then(report=>console.log("EA sync",JSON.stringify(report))).catch(e=>console.error("Sync failed",String(e))));},
 async fetch(req,env){
 const path=new URL(req.url).pathname;
 if(path==="/diagnostics" && req.method==="GET")return Response.json({version:"1.2",importTokenConfigured:typeof env.IMPORT_TOKEN==="string" && env.IMPORT_TOKEN.length>0},{headers:{"Cache-Control":"no-store"}});
 if(path==="/import" && req.method==="POST"){
 if(!env.IMPORT_TOKEN || req.headers.get("Authorization")!=="Bearer "+env.IMPORT_TOKEN)return Response.json({error:"Unauthorized"},{status:401});
 try{
 const raw=await req.text(); if(raw.length>5000000)return Response.json({error:"Too large"},{status:413});
 const rows=JSON.parse(raw); if(!Array.isArray(rows)||rows.length>200)return Response.json({error:"Invalid match array"},{status:400});
 await env.DB.prepare("CREATE TABLE IF NOT EXISTS ea_matches (id TEXT PRIMARY KEY,payload TEXT NOT NULL,updated TEXT NOT NULL)").run();
 let saved=0,skipped=0;
 for(const m of rows){if(!m || !/^\d+$/.test(String(m.matchId)) || !m.clubs?.[CLUB]){skipped++;continue;} const id=String(m.matchId); const old=await env.DB.prepare("SELECT payload FROM ea_matches WHERE id=?").bind(id).first(); if(old){skipped++;continue;} await env.DB.prepare("INSERT OR IGNORE INTO ea_matches VALUES (?,?,?)").bind(id,JSON.stringify(m),new Date().toISOString()).run();saved++;}
 return Response.json({saved,skipped});
 }catch(e){return Response.json({error:"Import failed"},{status:400});}
 }
 if(req.method!=="GET")return new Response("Method not allowed",{status:405});
 try{
 if(path==="/status"){const row=await env.DB.prepare("SELECT payload FROM sync_status WHERE id=1").first();return Response.json(row?JSON.parse(row.payload):{status:"pending"},{headers:{"Cache-Control":"no-store"}});}
 if(path==="/matches"){const rows=await env.DB.prepare("SELECT payload FROM ea_matches ORDER BY json_extract(payload,'$.timestamp') DESC LIMIT 100").all();return Response.json({matches:rows.results.map(r=>JSON.parse(r.payload))},{headers:{"Access-Control-Allow-Origin":"https://losintocablesfc.pages.dev","Cache-Control":"no-store"}});}
 return new Response("Not found",{status:404});
 }catch(e){return Response.json({error:"Archive unavailable"},{status:503});}
 }
};