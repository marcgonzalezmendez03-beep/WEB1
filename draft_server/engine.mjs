const positions=["POR","DFC","LAT","MC","MCO","DC","EXT"];
const initial=()=>({version:0,status:"closed",edition:1,title:"DRAFT INTOCABLES",size:11,seconds:30,offerSize:5,teams:[{name:"Intocables Azul",players:[]},{name:"Intocables Oro",players:[]}],players:[],picks:[],history:[],deadline:null,rankings:[],approvalRequired:false,autoPick:false,scheduledAt:"",events:[]});
function demoInitial(){
 const s=initial();s.title="Draft de prueba · 11 contra 11";s.status="open";s.autoPick=false;
 const players=[
 ["Álex Molina","POR"],["Dani Rojas","POR"],["Adrián Vega","POR"],["Hugo Martín","POR","DFC"],
 ["Sergio Navarro","DFC"],["Iván Costa","DFC"],["Pablo Herrera","DFC","LAT"],["Diego Torres","DFC"],
 ["Rubén Vidal","DFC","MC"],["Óscar Luna","DFC"],["Mario Gil","DFC","LAT"],["Joel Ramos","DFC"],
 ["Marcos Reyes","LAT","DFC"],["Nico Santos","LAT"],["Álvaro Cruz","LAT","MC"],["Eric Moreno","LAT"],["Ángel Pardo","LAT"],
 ["Marc Soler","MC","DC"],["David León","MC"],["Javi Ortega","MC","DFC"],["Raúl Méndez","MC"],["Pol Ferrer","MC","LAT"],["Álex Romero","MC"],["Lucas Sierra","MC"],
 ["Bruno Rivas","DC"],["Leo Castillo","DC","MC"],["Samu López","DC"],["Iker Álvarez","DC"],["Héctor Díaz","DC","LAT"],["Mateo Ruiz","DC"]
 ];
 s.players=players.map(([name,...positions],i)=>({id:"demo-"+(i+1),name,positions,elo:1000+((i*37)%220),platform:"Prueba",source:"Prueba",approved:true}));
 for(const [i,index] of [17,20].entries()){const p=s.players[index];s.teams[i].captain=p.name;s.teams[i].captainPlayerId=p.id}
 event(s,"Prueba preparada: 30 jugadores ficticios, 2 equipos de 11");return s
}
const json=(data,status=200)=>Response.json(data,{status,headers:{"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
const trim=(x,n=50)=>String(x??"").trim().slice(0,n);
const int=(x,min,max,fallback)=>Number.isFinite(Number(x))?Math.max(min,Math.min(max,Math.trunc(Number(x)))):fallback;
const turn=s=>{if(Array.isArray(s.draftOrder))return s.draftOrder[s.picks.length];const n=s.teams.length,r=Math.floor(s.picks.length/n),i=s.picks.length%n;return r%2?n-1-i:i};
const pickTotal=s=>Array.isArray(s.draftOrder)?s.draftOrder.length:s.teams.length*s.size;
const assigned=(s,id)=>s.teams.some(t=>t.players.some(p=>p.id===id));
function clearCaptain(t){delete t.captainHash;delete t.captainPlayerId;t.captain=""}
function clearDeparted(s){for(const t of s.teams)if(t.captainPlayerId&&!s.players.some(p=>p.id===t.captainPlayerId&&p.approved!==false))clearCaptain(t)}
const active=s=>["live","paused","ready"].includes(s.status);
const digest=async x=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(x))),b=>b.toString(16).padStart(2,"0")).join("");
const event=(s,msg)=>{s.events.unshift({time:Date.now(),msg});s.events=s.events.slice(0,40)};
function normalize(s){if(!active(s))s.size=11;s.offerSize=[3,4,5].includes(s.offerSize)?s.offerSize:5;s.events??=[];s.rankings??=[];s.history??=[];s.autoPick??=false;s.approvalRequired??=false;s.scheduledAt??="";for(const t of s.teams)t.players??=[];return s}
function publicState(s){const safe=structuredClone(s);delete safe.lastTwitchCommands;for(const t of safe.teams)t.hasCaptain=Boolean(t.captainHash||t.captainPlayerId);const clean=x=>{if(!x||typeof x!=="object")return;if(Array.isArray(x)){x.forEach(clean);return}delete x.captainHash;delete x.accountId;delete x.twitchId;Object.values(x).forEach(clean)};clean(safe);return safe}
const ADMIN_USER="mgmendez2121";
const ADMIN_PLAYER_ID="li-admin-player";
const ADMIN_TWITCH_ALIASES=new Set(["mgmendez2121","losintocablesfc"]);
const userKey=x=>String(x||"").trim().toLowerCase();
const adminDraftEntry=p=>p.accountId===ADMIN_PLAYER_ID||(!p.accountId&&Boolean(p.twitchId)&&ADMIN_TWITCH_ALIASES.has(userKey(p.name)));
function ownsDraftEntry(identity,p){if(identity.id===ADMIN_PLAYER_ID)return adminDraftEntry(p);return identity.role==="twitch"?p.twitchId===identity.id&&!p.accountId:p.accountId===identity.id||(!p.accountId&&Boolean(identity.twitchId)&&p.twitchId===identity.twitchId)}
function mergeAdminDraftEntries(s){
 if(active(s))return false;
 const matches=s.players.filter(adminDraftEntry);if(!matches.length)return false;
 const keep=matches.find(p=>s.teams.some(t=>t.captainPlayerId===p.id))||matches.find(p=>p.accountId===ADMIN_PLAYER_ID)||matches[0];
 const before=JSON.stringify(keep);
 keep.accountId=ADMIN_PLAYER_ID;keep.name=ADMIN_USER;
 if(matches.some(p=>p.approved!==false))keep.approved=true;
 const ids=new Set(matches.map(p=>p.id));
 for(const t of s.teams)if(ids.has(t.captainPlayerId)){if(t.captainPlayerId===keep.id){t.captain=keep.name}else clearCaptain(t)}
 if(s.lastTwitchCommands){for(const p of matches)if(p.twitchId&&s.lastTwitchCommands[p.twitchId])s.lastTwitchCommands[ADMIN_PLAYER_ID]=Math.max(s.lastTwitchCommands[ADMIN_PLAYER_ID]||0,s.lastTwitchCommands[p.twitchId]);}
 s.players=s.players.filter(p=>!ids.has(p.id)||p.id===keep.id);
 return matches.length>1||before!==JSON.stringify(keep);
}
async function twitchDraftIdentity(env,e){
 const name=trim(e.chatter_user_login,40),id=String(e.chatter_user_id||"");
 if(ADMIN_TWITCH_ALIASES.has(userKey(name))){const me=await ensureAdminPlayer(env);return {...me,role:"player",name:ADMIN_USER,linkedEa:ADMIN_USER,twitchId:id}}
 await accountSchema(env);
 const row=await env.DB.prepare("SELECT "+accountColumns+" FROM draft_twitch_links l JOIN draft_accounts a ON a.id=l.account_id LEFT JOIN draft_account_meta m ON m.account_id=a.id WHERE l.twitch_id=?").bind(id).first();
 if(row)return accountFromRow(row);
 return {role:"twitch",id,name,platform:"Sin indicar"}
}
// Only a verified Twitch ID can claim a chat-only entry. Never claim another web account.
function mergeLinkedDraftEntries(s,identity){
 if(active(s)||!identity?.twitchId||identity.id===ADMIN_PLAYER_ID||identity.role!=="player")return false;
 const matches=s.players.filter(p=>ownsDraftEntry(identity,p));if(!matches.length)return false;
 const ids=new Set(matches.map(p=>p.id)),name=identity.linkedEa||identity.name;
 if(s.players.some(p=>!ids.has(p.id)&&userKey(p.name)===userKey(name)))throw Error("El nombre de EA ya está inscrito por otro perfil. Contacta con administración");
 const keep=matches.find(p=>s.teams.some(t=>t.captainPlayerId===p.id))||matches.find(p=>p.accountId===identity.id)||matches[0];
 const before=JSON.stringify(keep);
 const latest=matches.reduce((a,b)=>(b.positionsUpdatedAt||0)>(a.positionsUpdatedAt||0)?b:a,keep);
 keep.positions=latest.positions;keep.positionsUpdatedAt=latest.positionsUpdatedAt||0;
 keep.accountId=identity.id;keep.twitchId=identity.twitchId;keep.name=name;
 if(matches.some(p=>p.approved!==false))keep.approved=true;
 for(const t of s.teams)if(ids.has(t.captainPlayerId)){if(t.captainPlayerId===keep.id)t.captain=name;else clearCaptain(t)}
 if(s.lastTwitchCommands?.[identity.twitchId])s.lastTwitchCommands[identity.id]=Math.max(s.lastTwitchCommands[identity.id]||0,s.lastTwitchCommands[identity.twitchId]);
 s.players=s.players.filter(p=>!ids.has(p.id)||p.id===keep.id);
 return matches.length>1||before!==JSON.stringify(keep)
}
async function reconcileVerifiedEntries(env,s){
 if(active(s)||env.DEMO_MODE)return false;
 const ids=[...new Set(s.players.filter(p=>!p.accountId&&p.twitchId).map(p=>p.twitchId))];if(!ids.length)return false;
 await accountSchema(env);
 const rows=await env.DB.prepare("SELECT "+accountColumns+" FROM draft_twitch_links l JOIN draft_accounts a ON a.id=l.account_id LEFT JOIN draft_account_meta m ON m.account_id=a.id WHERE l.twitch_id IN (SELECT value FROM json_each(?))").bind(JSON.stringify(ids)).all();
 let changed=false;for(const row of rows.results)if(mergeLinkedDraftEntries(s,accountFromRow(row)))changed=true;return changed
}
function twitchLogin(raw){const login=userKey(raw).replace(/^@/,"");if(!/^[a-z0-9_]{2,25}$/.test(login)||ADMIN_TWITCH_ALIASES.has(login))throw Error("Introduce tu usuario personal de Twitch, sin espacios");return login}
async function beginTwitchLink(env,me,login){
 if(me.id===ADMIN_PLAYER_ID)throw Error("Las dos cuentas del club ya comparten perfil");
 if(me.twitchId)throw Error("Tu Twitch ya está verificado");
 login=twitchLogin(login);
 const code=randomHex(12),hash=await digest(code),expires=Date.now()+10*60*1000;
 const r=await env.DB.prepare("INSERT INTO draft_twitch_links(account_id,pending_login,code_hash,expires_at) VALUES (?,?,?,?) ON CONFLICT(account_id) DO UPDATE SET pending_login=excluded.pending_login,code_hash=excluded.code_hash,expires_at=excluded.expires_at WHERE draft_twitch_links.twitch_id IS NULL").bind(me.id,login,hash,expires).run();
 if(!r.meta.changes)throw Error("Tu Twitch ya está verificado");
 return {command:"!vincular "+code,login,expiresAt:expires}
}
async function verifyTwitchLink(env,e,raw){
 const code=String(raw||"").trim().toLowerCase(),login=userKey(e.chatter_user_login),id=String(e.chatter_user_id||"");
 if(!/^[a-f0-9]{24}$/.test(code)||!id||ADMIN_TWITCH_ALIASES.has(login))return "No se pudo verificar el código. Genera uno en Mi perfil.";
 const hash=await digest(code),now=Date.now();
 const row=await env.DB.prepare("SELECT "+accountColumns+" FROM draft_twitch_links l JOIN draft_accounts a ON a.id=l.account_id LEFT JOIN draft_account_meta m ON m.account_id=a.id WHERE l.code_hash=? AND l.pending_login=? AND l.expires_at>? AND l.twitch_id IS NULL").bind(hash,login,now).first();
 if(!row||row.id===ADMIN_PLAYER_ID)return "Código incorrecto, caducado o de otra cuenta de Twitch.";
 const identity={...accountFromRow(row),twitchId:id,twitchLogin:login};
 // Bind the identity and reconcile the editable draft in one D1 transaction. Bump
 // the state revision even when no signup exists so a concurrent start cannot
 // commit a stale list that was read before verification.
 for(let i=0;i<4;i++){
  const draft=await state(env);if(active(draft))return "Espera a que termine el draft para vincular tu perfil.";
  try{mergeLinkedDraftEntries(draft,identity)}catch(err){return err.message}
  let result;try{result=await env.DB.batch([
   env.DB.prepare("UPDATE draft_twitch_links SET twitch_id=?,verified_login=?,code_hash=NULL,pending_login='',expires_at=0 WHERE account_id=? AND code_hash=? AND pending_login=? AND expires_at>? AND twitch_id IS NULL AND EXISTS (SELECT 1 FROM draft_state WHERE id=1 AND version=? AND json_extract(data,'$.status') IN ('open','closed'))").bind(id,login,row.id,hash,login,Date.now(),draft.version),
   env.DB.prepare("UPDATE draft_state SET version=version+1,data=? WHERE id=1 AND version=? AND EXISTS (SELECT 1 FROM draft_twitch_links WHERE account_id=? AND twitch_id=? AND code_hash IS NULL)").bind(JSON.stringify(draft),draft.version,row.id,id)
  ])}catch(err){return "No se pudo vincular Twitch. Comprueba que no esté vinculado a otro perfil."}
  if(result[0].meta.changes&&result[1].meta.changes)return "Twitch verificado. Desde ahora tus comandos usan tu perfil de la web.";
  if(result[1].meta.changes&&!result[0].meta.changes)return "Tu Twitch ya está verificado.";
 }
 return "No se pudo verificar el código o la lista ha cambiado. Prueba de nuevo."
}

const adminCookie=(token,max)=>"li_admin_session="+token+"; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age="+max;
async function adminSign(env,payload){const key=await crypto.subtle.importKey("raw",new TextEncoder().encode(env.ADMIN_KEY),{name:"HMAC",hash:"SHA-256"},false,["sign"]);return Array.from(new Uint8Array(await crypto.subtle.sign("HMAC",key,new TextEncoder().encode(payload))),x=>x.toString(16).padStart(2,"0")).join("")}
async function adminSession(req,env){if(!env.ADMIN_KEY)return false;const token=(req.headers.get("Cookie")||"").split(";").map(x=>x.trim()).find(x=>x.startsWith("li_admin_session="))?.slice(17)||"";const match=token.match(/^(\d{13})\.([a-f0-9]{32})\.([a-f0-9]{64})$/);if(!match||Number(match[1])<=Date.now())return false;return same(match[3],await adminSign(env,match[1]+"."+match[2]))}
async function createAdminSession(env){const max=8*60*60,payload=(Date.now()+max*1000)+"."+randomHex(16);return new Response(JSON.stringify({ok:true,role:"admin"}),{headers:{"Content-Type":"application/json","Cache-Control":"no-store","Set-Cookie":adminCookie(payload+"."+await adminSign(env,payload),max)}})}
async function adminLogin(req,env){if(req.headers.get("origin")&&req.headers.get("origin")!==new URL(req.url).origin)return json({error:"Origen inválido"},403);if((Number(req.headers.get("content-length"))||0)>10000)return json({error:"Petición demasiado grande"},413);await accountSchema(env);await rateLimit(env,req,"admin-login",15);const a=await req.json();if(String(a.name||"").trim().toLowerCase()!==ADMIN_USER||!env.ADMIN_KEY||!same(String(a.password||""),env.ADMIN_KEY))return json({error:"Usuario o contraseña incorrectos"},401);return createAdminSession(env)}
async function auth(req,env,s){const key=req.headers.get("authorization")?.replace(/^Bearer /,"")||"";if(await adminSession(req,env)||key&&env.ADMIN_KEY&&same(key,env.ADMIN_KEY))return {...await ensureAdminPlayer(env),role:"admin"};if(key&&key.length<=128){const hash=await digest(key);const i=s.teams.findIndex(t=>t.captainHash===hash);if(i!==-1)return {role:"captain",team:i,name:s.teams[i].name}}const me=await accountIdentity(req,env);if(!me)return {role:"guest"};const team=s.teams.findIndex(t=>t.captainPlayerId&&s.players.some(p=>p.id===t.captainPlayerId&&ownsDraftEntry(me,p)&&p.approved!==false));if(team>=0)me.captainTeam=team;return me}
const draftPositions=["POR","DFC","MC","LAT","DC"];
const roleMap={GK:"POR",POR:"POR",PORTERO:"POR",DFC:"DFC",CB:"DFC",DEFENSA:"DFC",DEF:"DFC",MC:"MC",MCD:"MC",MCO:"MC",CM:"MC",CDM:"MC",CAM:"MC",MEDIO:"MC",LAT:"LAT",LI:"LAT",LD:"LAT",LB:"LAT",RB:"LAT",CAI:"LAT",CAD:"LAT",CARRIL:"LAT",CARR:"LAT",CARRILERO:"LAT",DC:"DC",ST:"DC",EI:"DC",ED:"DC",EXT:"DC",DELANTERO:"DC"};
const canonical=x=>roleMap[String(x||"").toUpperCase()]||null;
function parsePositions(raw){const tokens=Array.isArray(raw)?raw:String(raw||"").trim().split(/[ ,/]+/);if(tokens.some(x=>["TODAS","ALL","TODO"].includes(String(x).toUpperCase())))return [...draftPositions];return [...new Set(tokens.map(canonical).filter(Boolean))]}
const enc=new TextEncoder(),hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
const randomHex=n=>hex(crypto.getRandomValues(new Uint8Array(n)));
function same(a,b){if(typeof a!=="string"||typeof b!=="string"||a.length!==b.length)return false;let d=0;for(let i=0;i<a.length;i++)d|=a.charCodeAt(i)^b.charCodeAt(i);return d===0}
let schemaPromise;
async function accountSchema(env){if(!schemaPromise)schemaPromise=env.DB.batch([
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_accounts (id TEXT PRIMARY KEY, login TEXT NOT NULL UNIQUE, name TEXT NOT NULL, salt TEXT NOT NULL, password_hash TEXT NOT NULL, platform TEXT NOT NULL, positions TEXT NOT NULL, failures INTEGER NOT NULL DEFAULT 0, lock_until INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_account_meta (account_id TEXT PRIMARY KEY, chat_name TEXT NOT NULL DEFAULT '', adult_confirmed INTEGER NOT NULL DEFAULT 0, requested_ea TEXT NOT NULL DEFAULT '', linked_ea TEXT NOT NULL DEFAULT '', link_status TEXT NOT NULL DEFAULT 'pending', requested_at INTEGER NOT NULL DEFAULT 0)"),
 env.DB.prepare("CREATE UNIQUE INDEX IF NOT EXISTS draft_link_unique ON draft_account_meta(linked_ea COLLATE NOCASE) WHERE linked_ea<>''"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_twitch_links (account_id TEXT PRIMARY KEY, twitch_id TEXT UNIQUE, verified_login TEXT NOT NULL DEFAULT '', pending_login TEXT NOT NULL DEFAULT '', code_hash TEXT UNIQUE, expires_at INTEGER NOT NULL DEFAULT 0)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_sessions (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL, expires_at INTEGER NOT NULL)"),
 env.DB.prepare("CREATE INDEX IF NOT EXISTS draft_sessions_account_idx ON draft_sessions(account_id)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_auth_limits (key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires_at INTEGER NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_twitch_events (id TEXT PRIMARY KEY, created_at INTEGER NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_twitch_config (id INTEGER PRIMARY KEY CHECK(id=1), broadcaster TEXT NOT NULL, bot TEXT NOT NULL, login TEXT NOT NULL, status TEXT NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_twitch_oauth (state_hash TEXT PRIMARY KEY, expected TEXT NOT NULL, redirect TEXT NOT NULL, expires_at INTEGER NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_twitch_private (id INTEGER PRIMARY KEY CHECK(id=1), event_secret TEXT NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_intos_wallets (account_id TEXT PRIMARY KEY, version INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL)"),
 env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_intos_adjustments (account_id TEXT NOT NULL, request_id TEXT NOT NULL, actor_id TEXT NOT NULL, mode TEXT NOT NULL, amount INTEGER NOT NULL, delta INTEGER NOT NULL, balance_before INTEGER NOT NULL, balance_after INTEGER NOT NULL, reason TEXT NOT NULL, created_at INTEGER NOT NULL, PRIMARY KEY(account_id,request_id))"),
 env.DB.prepare("CREATE INDEX IF NOT EXISTS draft_intos_adjustments_date ON draft_intos_adjustments(created_at DESC)"),
 env.DB.prepare("CREATE TRIGGER IF NOT EXISTS draft_intos_adjustment_log AFTER UPDATE OF data ON draft_intos_wallets WHEN json_extract(NEW.data,'$.recent[0].type')='admin' AND json_extract(NEW.data,'$.recent[0].id') IS NOT json_extract(OLD.data,'$.recent[0].id') BEGIN INSERT INTO draft_intos_adjustments(account_id,request_id,actor_id,mode,amount,delta,balance_before,balance_after,reason,created_at) VALUES (NEW.account_id,json_extract(NEW.data,'$.recent[0].id'),json_extract(NEW.data,'$.recent[0].actorId'),json_extract(NEW.data,'$.recent[0].mode'),json_extract(NEW.data,'$.recent[0].amount'),json_extract(NEW.data,'$.recent[0].delta'),json_extract(OLD.data,'$.balance'),json_extract(NEW.data,'$.balance'),json_extract(NEW.data,'$.recent[0].reason'),json_extract(NEW.data,'$.recent[0].time')); END")
 ]).catch(e=>{schemaPromise=null;throw e});await schemaPromise}
async function passwordHash(password,salt){const key=await crypto.subtle.importKey("raw",enc.encode(password),{name:"PBKDF2"},false,["deriveBits"]);return hex(await crypto.subtle.deriveBits({name:"PBKDF2",salt:enc.encode(salt),iterations:100000,hash:"SHA-256"},key,256))}
async function rateLimit(env,req,kind,max){const ip=req.headers.get("X-Draft-Client-IP")||"unknown";const k=await digest(kind+":"+ip+":"+Math.floor(Date.now()/900000));let r=await env.DB.prepare("INSERT INTO draft_auth_limits (key,count,expires_at) VALUES (?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1 RETURNING count").bind(k,Date.now()+900000).first();if(r.count>max)throw Error("Demasiados intentos. Prueba en 15 minutos.")}
function readCookie(req){return (req.headers.get("Cookie")||"").split(";").map(x=>x.trim()).find(x=>x.startsWith("li_session="))?.slice(11)||""}
const cookie=(token,max)=>"li_session="+token+"; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age="+max;
async function createSession(env,id){const token=randomHex(32),hash=await digest(token),max=60*60*24*30;await env.DB.prepare("INSERT INTO draft_sessions (token_hash,account_id,expires_at) VALUES (?,?,?)").bind(hash,id,Date.now()+max*1000).run();return cookie(token,max)}
function accountFromRow(a){return a?{role:"player",id:a.id,name:a.name,platform:a.platform,positions:[],chatName:a.chat_name||"",adultConfirmed:!!a.adult_confirmed,requestedEa:a.requested_ea||"",linkedEa:a.linked_ea||"",linkStatus:a.link_status||"unlinked",twitchId:a.twitch_id||"",twitchLogin:a.verified_login||""}:null}
const accountColumns="a.id,a.name,a.platform,a.positions,m.chat_name,m.adult_confirmed,m.requested_ea,m.linked_ea,m.link_status,l.twitch_id,l.verified_login";
async function ensureAdminPlayer(env){await accountSchema(env);const id=ADMIN_PLAYER_ID;let a=await env.DB.prepare("SELECT "+accountColumns+" FROM draft_accounts a LEFT JOIN draft_account_meta m ON m.account_id=a.id LEFT JOIN draft_twitch_links l ON l.account_id=a.id WHERE a.id=?").bind(id).first();if(!a){await env.DB.batch([env.DB.prepare("INSERT OR IGNORE INTO draft_accounts(id,login,name,salt,password_hash,platform,positions,created_at) VALUES (?,?,?,?,?,?,?,?)").bind(id,"!internal-admin-player",ADMIN_USER,randomHex(16),randomHex(32),"Sin indicar","[]",Date.now()),env.DB.prepare("INSERT OR IGNORE INTO draft_account_meta(account_id,requested_ea,link_status,requested_at) VALUES (?,?,'pending',?)").bind(id,ADMIN_USER,Date.now())]);a=await env.DB.prepare("SELECT "+accountColumns+" FROM draft_accounts a LEFT JOIN draft_account_meta m ON m.account_id=a.id LEFT JOIN draft_twitch_links l ON l.account_id=a.id WHERE a.id=?").bind(id).first()}return accountFromRow(a)}
async function northflankAccount(env,name){
 if(!/^[a-z0-9_-]{3,32}$/.test(name)||name==="admin")return null;
 await accountSchema(env);const id="nf:"+name;
 await env.DB.prepare("INSERT OR IGNORE INTO draft_accounts(id,login,name,salt,password_hash,platform,positions,created_at) VALUES (?,?,?,?,?,?,?,?)").bind(id,"!nf-"+name,name,randomHex(16),randomHex(32),"Sin indicar","[]",Date.now()).run();
 return accountFromRow(await env.DB.prepare("SELECT "+accountColumns+" FROM draft_accounts a LEFT JOIN draft_account_meta m ON m.account_id=a.id LEFT JOIN draft_twitch_links l ON l.account_id=a.id WHERE a.id=?").bind(id).first())
}
async function accountIdentity(req,env){const key=req.headers.get("authorization")?.replace(/^Bearer /,"")||"";if(await adminSession(req,env)||key&&env.ADMIN_KEY&&same(key,env.ADMIN_KEY))return ensureAdminPlayer(env);if(env.NORTHFLANK_MODE)return env.NORTHFLANK_USER?await northflankAccount(env,env.NORTHFLANK_USER):null;const token=readCookie(req);if(!/^[a-f0-9]{64}$/.test(token))return null;await accountSchema(env);const a=await env.DB.prepare("SELECT "+accountColumns+" FROM draft_sessions s JOIN draft_accounts a ON a.id=s.account_id LEFT JOIN draft_account_meta m ON m.account_id=a.id LEFT JOIN draft_twitch_links l ON l.account_id=a.id WHERE s.token_hash=? AND s.expires_at>?").bind(await digest(token),Date.now()).first();return accountFromRow(a)}

function accountView(identity,s){if(!["player","admin"].includes(identity.role))return identity;const entry=s.players.find(p=>ownsDraftEntry(identity,p)),selected=s.teams.find(t=>t.players.some(p=>ownsDraftEntry(identity,p)));return {role:identity.role,captainTeam:identity.captainTeam??null,name:identity.name,platform:identity.platform,positions:[],chatName:identity.chatName,adultConfirmed:identity.adultConfirmed,requestedEa:identity.requestedEa,linkedEa:identity.linkedEa,linkStatus:identity.linkStatus,twitchLogin:identity.twitchLogin||"",entry:entry?{id:entry.id,positions:entry.positions,approved:entry.approved!==false,team:selected?.name||null}:null}}
function eaId(x){const v=String(x||"").trim();if(!/^[a-zA-Z0-9_.-]{2,40}$/.test(v))throw Error("Introduce un EA ID válido");return v}
function chatName(x){const v=String(x||"").trim();if(!v||v.length>60||/[<>]/.test(v))throw Error("Introduce tu usuario de Twitch o TikTok");return v}
async function accountAdmin(req,env,list){const identity=await auth(req,env,await state(env));if(identity.role!=="admin")return json({error:"Acceso de administración requerido"},403);await accountSchema(env);if(list){const rows=await env.DB.prepare("SELECT a.id,a.name,m.chat_name,m.adult_confirmed,m.requested_ea,m.linked_ea,m.link_status FROM draft_accounts a LEFT JOIN draft_account_meta m ON m.account_id=a.id "+(env.NORTHFLANK_MODE?"WHERE a.id LIKE 'nf:%' OR a.id='li-admin-player' ":"")+"ORDER BY CASE WHEN m.link_status='pending' THEN 0 ELSE 1 END,a.created_at DESC LIMIT 1000").all();return json({accounts:rows.results})}if(req.headers.get("origin")&&req.headers.get("origin")!==new URL(req.url).origin)return json({error:"Origen inválido"},403);const a=await req.json();if(!["approve","reject"].includes(a.action))throw Error("Acción inválida");const ea=eaId(a.ea);if(env.NORTHFLANK_MODE&&!String(a.id).startsWith("nf:")&&a.id!==ADMIN_PLAYER_ID)throw Error("Cuenta no vinculada al club");if(a.action==="approve"&&ADMIN_TWITCH_ALIASES.has(userKey(ea))&&String(a.id)!==ADMIN_PLAYER_ID)throw Error("Ese EA ID está reservado para el perfil del club");let r;try{r=await env.DB.prepare(a.action==="approve"?"UPDATE draft_account_meta SET linked_ea=requested_ea,link_status='approved' WHERE account_id=? AND requested_ea=? AND link_status='pending'":"UPDATE draft_account_meta SET link_status='rejected' WHERE account_id=? AND requested_ea=? AND link_status='pending'").bind(String(a.id),ea).run()}catch(e){throw Error("Este EA ID ya está vinculado a otra cuenta")}if(!r.meta.changes)throw Error("La solicitud ha cambiado. Actualiza el panel");return json({ok:true})}
async function accounts(req,env,path){await accountSchema(env);const origin=req.headers.get("origin");if(origin&&origin!==new URL(req.url).origin)return json({error:"Origen inválido"},403);if((Number(req.headers.get("content-length"))||0)>10000)return json({error:"Petición demasiado grande"},413);
 if(path==="logout"){const token=readCookie(req);if(/^[a-f0-9]{64}$/.test(token))await env.DB.prepare("DELETE FROM draft_sessions WHERE token_hash=?").bind(await digest(token)).run();const headers=new Headers({"Content-Type":"application/json","Cache-Control":"no-store"});headers.append("Set-Cookie",cookie("",0));headers.append("Set-Cookie",adminCookie("",0));return new Response(JSON.stringify({ok:true}),{headers})}
 const a=await req.json();if(path==="twitch-link"){const me=await accountIdentity(req,env);if(!me)return json({error:"Inicia sesión"},401);await rateLimit(env,req,"twitch-link:"+me.id,10);return json(await beginTwitchLink(env,me,a.login))}if(path==="profile"||path==="link"){const me=await accountIdentity(req,env);if(!me)return json({error:"Inicia sesión"},401);if(path==="profile"){const chat=chatName(a.chatName);if(!me.adultConfirmed&&a.ageConfirmed!==true)throw Error("Confirma que tienes 18 años o más");await env.DB.prepare("INSERT INTO draft_account_meta(account_id,chat_name,adult_confirmed,link_status) VALUES (?,?,1,'unlinked') ON CONFLICT(account_id) DO UPDATE SET chat_name=excluded.chat_name,adult_confirmed=1").bind(me.id,chat).run()}else{const ea=eaId(a.ea);if(me.linkedEa.toLowerCase()===ea.toLowerCase())throw Error("Ya tienes este EA ID vinculado");await env.DB.prepare("INSERT INTO draft_account_meta(account_id,requested_ea,link_status,requested_at) VALUES (?,?,'pending',?) ON CONFLICT(account_id) DO UPDATE SET requested_ea=excluded.requested_ea,link_status='pending',requested_at=excluded.requested_at").bind(me.id,ea,Date.now()).run()}return json({ok:true})}
 if(path!=="register"&&path!=="login")return json({error:"Ruta inválida"},404);
 await rateLimit(env,req,path,path==="register"?20:35);
 const name=String(a.name||"").trim(),login=name.toLowerCase(),password=String(a.password||"");if(path==="login"&&login===ADMIN_USER&&env.ADMIN_KEY&&same(password,env.ADMIN_KEY))return createAdminSession(env);if(!/^[a-zA-Z0-9_.-]{2,40}$/.test(name))throw Error("El EA ID debe tener entre 2 y 40 caracteres válidos");if(password.length<3||password.length>128)throw Error("La contraseña debe tener entre 3 y 128 caracteres");
 let id;
 if(path==="register"){const chat=chatName(a.chatName);if(a.ageConfirmed!==true)throw Error("Confirma que tienes 18 años o más");if(ADMIN_TWITCH_ALIASES.has(login))throw Error("Ese usuario está reservado para el perfil del club");const old=await env.DB.prepare("SELECT id FROM draft_accounts WHERE login=?").bind(login).first();if(old)throw Error("Ese EA ID ya está registrado");id=crypto.randomUUID();const salt=randomHex(16),hash=await passwordHash(password,salt);try{await env.DB.batch([env.DB.prepare("INSERT INTO draft_accounts (id,login,name,salt,password_hash,platform,positions,created_at) VALUES (?,?,?,?,?,?,?,?)").bind(id,login,name,salt,hash,"Sin indicar","[]",Date.now()),env.DB.prepare("INSERT INTO draft_account_meta(account_id,chat_name,adult_confirmed,requested_ea,link_status,requested_at) VALUES (?,?,1,?,'pending',?)").bind(id,chat,name,Date.now())])}catch{throw Error("No se pudo crear la cuenta. Comprueba el EA ID.")}}
 else {const acc=await env.DB.prepare("SELECT id,salt,password_hash,failures,lock_until FROM draft_accounts WHERE login=?").bind(login).first();if(!acc){await passwordHash(password,"missing-account-salt");throw Error("EA ID o contraseña incorrectos")}if(acc.lock_until>Date.now())throw Error("Demasiados intentos. Prueba en 15 minutos.");const hash=await passwordHash(password,acc.salt);if(!same(hash,acc.password_hash)){await env.DB.prepare("UPDATE draft_accounts SET failures=CASE WHEN failures>=4 THEN 0 ELSE failures+1 END,lock_until=CASE WHEN failures>=4 THEN ? ELSE lock_until END WHERE id=?").bind(Date.now()+900000,acc.id).run();throw Error("EA ID o contraseña incorrectos")}await env.DB.prepare("UPDATE draft_accounts SET failures=0,lock_until=0 WHERE id=?").bind(acc.id).run();id=acc.id}
 const tokenCookie=await createSession(env,id);return new Response(JSON.stringify({ok:true}),{headers:{"Content-Type":"application/json","Set-Cookie":tokenCookie,"Cache-Control":"no-store"}})}

function eligible(s){return s.players.filter(p=>p.approved!==false&&!assigned(s,p.id))}
function offered(s){const ids=new Set(s.offerIds||[]);return eligible(s).filter(p=>ids.has(p.id))}
function clearOffer(s){delete s.offerIds;delete s.offerFor;delete s.offerFallback;delete s.offerPolicy}
// A 3-5-2 has exactly these role capacities. A matching reserves scarce
// positions across every team rather than looking only at the current squad.
const formationRoles=["POR","DFC","DFC","DFC","LAT","MC","LAT","MC","MC","DC","DC"];
function matchCount(teams,pool,forced=null){
 const slots=teams.flatMap((_,team)=>formationRoles.map(role=>({team,role})));
 const byRole=new Map();for(let i=0;i<slots.length;i++){const r=slots[i].role;const list=byRole.get(r)||[];list.push(i);byRole.set(r,list)}
 const entries=teams.flatMap((t,team)=>t.players.map(p=>({p,team})));
 if(forced)entries.push({p:forced.p,team:forced.team});
 for(const p of pool)if(p.id!==forced?.p.id)entries.push({p,team:null});
 const edges=entries.map(({p,team})=>parsePositions(p.positions).flatMap(r=>(byRole.get(r)||[]).filter(i=>team===null||slots[i].team===team)));
 const assigned=new Int16Array(slots.length).fill(-1);let count=0;
 function add(i,seen){for(const j of edges[i]){if(seen[j])continue;seen[j]=1;if(assigned[j]===-1||add(assigned[j],seen)){assigned[j]=i;return true}}return false}
 for(let i=0;i<entries.length&&count<slots.length;i++)if(add(i,new Uint8Array(slots.length)))count++;
 return count
}
function newOffer(s){
 const pool=eligible(s);let team=turn(s);if(!s.teams[team]){clearOffer(s);return}
 // If this squad has no compatible player but another pending squad does,
 // defer this turn. Emergency picks happen only after compatible turns.
 if(Array.isArray(s.draftOrder)){
  const canFit=i=>{const t=s.teams[i],count=matchCount([t],[]);return pool.some(p=>matchCount([t],[],{p,team:0})>count)};
  if(!canFit(team)){
   const pending=s.draftOrder.slice(s.picks.length),target=pending.findIndex(i=>i!==team&&canFit(i));
   if(target>0){const deferred=s.draftOrder.splice(s.picks.length,target);s.draftOrder.push(...deferred);team=turn(s)}
  }
 }
 // Shuffle first so equally suitable players get equal chances.
 for(let i=pool.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[pool[i],pool[j]]=[pool[j],pool[i]]}
 const current=s.teams[team],local=matchCount([current],[]),global=matchCount(s.teams,pool);
 const valid=[],backup=[],outside=[];
 const primaryUsed=new Map();for(const p of current.players){const r=parsePositions(p.positions)[0];primaryUsed.set(r,(primaryUsed.get(r)||0)+1)}
 const primaryFit=p=>{const r=parsePositions(p.positions)[0];return (primaryUsed.get(r)||0)<formationRoles.filter(x=>x===r).length?1:0};
 for(const p of pool){
  const localAfter=matchCount([current],[],{p,team:0});
  if(localAfter<=local){outside.push(p);continue}
  const preserving=matchCount(s.teams,pool,{p,team})>=global;
  (preserving?valid:backup).push(p);
 }
 const limit=s.offerSize||5,sort=(a,b)=>primaryFit(b)-primaryFit(a);
 // Never offer a candidate who makes an otherwise feasible full set impossible.
 // If an incomplete pool creates a shortage, still prefer any player who fits.
 const chosen=valid.length?valid.sort(sort):backup.length?backup.sort(sort):outside;
 s.offerFallback=!valid.length&&!backup.length;
 s.offerIds=chosen.slice(0,limit).map(p=>p.id);s.offerFor=s.picks.length;s.offerPolicy=2
}
function ensureOffer(s){if(!["live","paused"].includes(s.status))return false;const ids=s.offerIds;if(s.offerPolicy===2&&s.offerFor===s.picks.length&&Array.isArray(ids)&&ids.length>0&&offered(s).length===ids.length)return false;newOffer(s);return true}
function pick(s,p,reason=""){if(s.status!=="live")throw Error("El draft no está activo");ensureOffer(s);if(!p||!s.offerIds.includes(p.id))throw Error("Elige uno de los jugadores de las cartas de este turno");const idx=turn(s),t=s.teams[idx];if(t.players.length>=s.size)throw Error("Plantilla completa");const order=s.picks.length+1,previousOffer=[...s.offerIds];t.players.push(p);s.picks.push({...p,team:t.name,pick:order,offerIds:previousOffer});event(s,t.name+" ficha a "+p.name+(reason?" · "+reason:""));if(s.picks.length===pickTotal(s)){s.status="ready";s.deadline=null;clearOffer(s);event(s,"Plantillas completas")}else {s.deadline=Date.now()+s.seconds*1000;newOffer(s)}}
function autoCandidate(s){ensureOffer(s);return (s.offerIds||[]).map(id=>eligible(s).find(p=>p.id===id)).filter(Boolean)[0]}

async function mutate(s,a,identity){const admin=identity.role==="admin";if(admin&&["join","withdraw"].includes(a.type))identity={...identity,role:"player"};const capt=identity.role==="captain"||Number.isInteger(identity.captainTeam);
 if(a.type==="join"){if(s.status!=="open")throw Error("La inscripción está cerrada");if(!["player","twitch"].includes(identity.role))throw Error("Inicia sesión para inscribirte");const name=identity.id===ADMIN_PLAYER_ID?ADMIN_USER:identity.linkedEa||identity.name,ps=parsePositions(a.positions);if(identity.id!==ADMIN_PLAYER_ID&&ADMIN_TWITCH_ALIASES.has(userKey(name)))throw Error("Ese nombre pertenece al perfil del club");if(!ps.length)throw Error("Selecciona al menos una posición");if(ps.length>2)throw Error("Selecciona una posición principal y como máximo una secundaria");mergeLinkedDraftEntries(s,identity);const own=p=>ownsDraftEntry(identity,p);const owned=s.players.filter(own);const existing=owned.find(p=>s.teams.some(t=>t.captainPlayerId===p.id))||owned[0];if(existing){const changed=JSON.stringify(existing.positions)!==JSON.stringify(ps)||owned.length>1;existing.positions=ps;existing.positionsUpdatedAt=Date.now();if(identity.role==="player"&&identity.twitchId){existing.accountId=identity.id;existing.twitchId=identity.twitchId}if(identity.id===ADMIN_PLAYER_ID){existing.accountId=ADMIN_PLAYER_ID;existing.name=ADMIN_USER;if(identity.twitchId)existing.twitchId=identity.twitchId}if(!s.approvalRequired)existing.approved=true;if(owned.length>1){s.players=s.players.filter(p=>!own(p)||p.id===existing.id);clearDeparted(s)}if(changed)event(s,name+" actualiza sus posiciones");return}
 if(s.players.some(p=>p.name.toLowerCase()===name.toLowerCase()))throw Error("Ese nombre ya está inscrito. Contacta con administración");if(s.players.length>=256)throw Error("Lista completa");const old=s.rankings.find(p=>p.name.toLowerCase()===name.toLowerCase());if(old&&identity.role==="player"&&identity.id!==ADMIN_PLAYER_ID&&!identity.linkedEa)throw Error("Vincula tu EA ID desde Mi cuenta para conservar tu ranking");s.players.push({id:crypto.randomUUID(),name,positions:ps,positionsUpdatedAt:Date.now(),elo:old?.elo??1000,platform:identity.platform||"Sin indicar",source:identity.role==="twitch"||identity.twitchId?"Twitch":"Web",...(identity.role==="player"?{accountId:identity.id,...(identity.twitchId?{twitchId:identity.twitchId}:{})}:{twitchId:identity.id}),approved:!s.approvalRequired});event(s,name+" se ha inscrito");return}
 if(a.type==="withdraw"){if(s.status!=="open")throw Error("La inscripción está cerrada");if(!["player","twitch"].includes(identity.role))throw Error("Inicia sesión");const own=p=>ownsDraftEntry(identity,p);const old=s.players.length;s.players=s.players.filter(p=>!own(p));if(old===s.players.length)throw Error("No estás inscrito");clearDeparted(s);event(s,identity.name+" ha salido de la lista");return}
 if(a.type==="pick"){if(!admin&&(!capt||(identity.captainTeam??identity.team)!==turn(s)))throw Error("No es tu turno");if(!admin&&s.deadline&&Date.now()>s.deadline)throw Error("Tiempo agotado; espera a administración");pick(s,eligible(s).find(p=>p.id===a.id));return}
 if(!admin)throw Error("Acceso de administración requerido");
 if(a.type==="manualAdd"){
  if(s.status==="ready")throw Error("Las plantillas ya están completas");
  const name=trim(a.name,40),ps=parsePositions(a.positions);
  if(!name||name.length<2||/[<>\x00-\x1f]/.test(name)||!ps.length||ps.length>2)throw Error("Introduce un nombre y una o dos posiciones válidas");
  if(s.players.some(p=>userKey(p.name)===userKey(name)))throw Error("El jugador ya está inscrito");
  if(s.players.length>=256)throw Error("Lista completa");
  s.players.push({id:crypto.randomUUID(),name,positions:ps,positionsUpdatedAt:Date.now(),elo:1000,platform:"Sin indicar",source:"Manual",approved:true});
  if(["live","paused"].includes(s.status)){clearOffer(s);newOffer(s)}
  event(s,name+" se ha inscrito manualmente");return
 }
 if(a.type==="lineup"||a.type==="autoLineup"){if(s.status!=="ready")throw Error("Espera a que terminen los picks");const t=s.teams[Number(a.team)];if(!t||t.players.length!==11)throw Error("Selecciona un equipo completo");if(a.type==="autoLineup"){delete t.lineup;return}const ids=a.ids;if(!Array.isArray(ids)||ids.length!==11||new Set(ids).size!==11||ids.some(id=>!t.players.some(p=>p.id===id)))throw Error("El once debe contener sus 11 jugadores, sin repetir");t.lineup=ids.slice();event(s,"Alineación 3-5-2 actualizada: "+t.name);return}
 if(a.type==="configure"){if(active(s))throw Error("Finaliza primero el draft");const teams=Array.isArray(a.teams)?a.teams.map(x=>trim(x)).filter(Boolean):[];if(teams.length<2||teams.length>16||new Set(teams.map(t=>t.toLowerCase())).size!==teams.length)throw Error("Configura entre 2 y 16 equipos únicos");s.title=trim(a.title,80)||"DRAFT INTOCABLES";s.size=11;s.seconds=int(a.seconds,15,180,30);s.offerSize=[3,4,5].includes(Number(a.offerSize))?Number(a.offerSize):s.offerSize;s.teams=teams.map(name=>({name,players:[],captainHash:s.teams.find(t=>t.name===name)?.captainHash||undefined,captainPlayerId:s.teams.find(t=>t.name===name)?.captainPlayerId||undefined,captain:s.teams.find(t=>t.name===name)?.captain||""}));s.picks=[];clearOffer(s);delete s.draftOrder;s.deadline=null;s.status=s.status==="open"?"open":"closed";s.approvalRequired=Boolean(a.approvalRequired);s.autoPick=Boolean(a.autoPick);s.scheduledAt=trim(a.scheduledAt,40);return}
 if(a.type==="open"||a.type==="close"){if(active(s))throw Error("Draft ya iniciado");s.status=a.type==="open"?"open":"closed";event(s,a.type==="open"?"Inscripciones abiertas":"Inscripciones cerradas");return}
 if(a.type==="approve"||a.type==="approveAll"){if(active(s))throw Error("Draft iniciado");for(const p of s.players)if(a.type==="approveAll"||p.id===a.id)p.approved=true;return}
 if(a.type==="remove"){if(active(s))throw Error("Draft iniciado");s.players=s.players.filter(p=>p.id!==a.id);clearDeparted(s);return}
 if(a.type==="captain"){const i=Number(a.team),t=s.teams[i];if(!Number.isInteger(i)||!t)throw Error("Equipo inválido");const p=s.players.find(p=>p.id===a.id&&p.approved!==false);if(!p)throw Error("Selecciona un jugador inscrito y aprobado");if(s.teams.some((x,j)=>j!==i&&x.captainPlayerId===p.id))throw Error("Ese jugador ya es capitán de otro equipo");if(active(s)&&!t.players.some(x=>x.id===p.id))throw Error("Durante el draft solo puedes elegir un jugador de ese equipo");delete t.captainHash;t.captain=p.name;t.captainPlayerId=p.id;event(s,p.name+" es capitán de "+t.name);return}
 if(a.type==="renameTeam"){if(active(s))throw Error("Cambia los nombres antes de empezar");const t=s.teams[Number(a.team)],name=trim(a.name,50);if(!t||!name||s.teams.some(x=>x!==t&&x.name.toLowerCase()===name.toLowerCase()))throw Error("Introduce un nombre de equipo único");t.name=name;return}
 if(a.type==="offerSize"){const n=Number(a.size);if(![3,4,5].includes(n))throw Error("Selecciona 3, 4 o 5 cartas");s.offerSize=n;event(s,"Opciones por próximo pick: "+n);return}
 if(a.type==="timer30"){if(active(s))throw Error("Cambia el tiempo antes de empezar");s.seconds=30;return}
 if(a.type==="revokeCaptain"){const t=s.teams[Number(a.team)];if(!t)throw Error("Equipo inválido");clearCaptain(t);event(s,"Capitanía revocada de "+t.name);return}
 if(a.type==="start"){if(active(s))throw Error("Draft ya iniciado");if(s.players.filter(p=>p.approved!==false).length<s.teams.length*s.size)throw Error("Faltan jugadores aprobados para completar las plantillas");clearDeparted(s);s.teams.forEach(t=>{const p=s.players.find(x=>x.id===t.captainPlayerId&&x.approved!==false);t.players=p?[p]:[];delete t.lineup});s.picks=[];s.draftOrder=[];const counts=s.teams.map(t=>t.players.length);for(let r=0;r<s.size;r++){const ids=s.teams.map((_,i)=>i);if(r%2)ids.reverse();for(const i of ids)if(counts[i]<s.size){s.draftOrder.push(i);counts[i]++}}s.status=s.draftOrder.length?"live":"ready";s.deadline=s.status==="live"?Date.now()+s.seconds*1000:null;if(s.status==="live")newOffer(s);else clearOffer(s);event(s,"Comienzan los picks · "+s.seconds+" segundos por turno");return}
 if(a.type==="pause"){if(s.status!=="live")throw Error("El draft no está activo");s.remaining=Math.max(0,s.deadline-Date.now());s.status="paused";s.deadline=null;event(s,"Draft pausado");return}
 if(a.type==="resume"){if(s.status!=="paused")throw Error("El draft no está pausado");s.status="live";s.deadline=Date.now()+Math.max(1000,s.remaining||s.seconds*1000);delete s.remaining;ensureOffer(s);event(s,"Draft reanudado");return}
 if(a.type==="extend"){if(s.status!=="live")throw Error("El draft no está activo");s.deadline=Math.max(Date.now(),s.deadline)+30000;return}
 if(a.type==="auto"){if(s.status!=="live")throw Error("El draft no está activo");pick(s,autoCandidate(s),"Selección automática");return}
 if(a.type==="undo"){if(!active(s)||!s.picks.length)throw Error("No hay selección que deshacer");const p=s.picks.pop();const t=s.teams.find(t=>t.name===p.team);if(t){t.players=t.players.filter(x=>x.id!==p.id);delete t.lineup}s.status="paused";s.deadline=null;s.remaining=s.seconds*1000;clearOffer(s);if(Array.isArray(p.offerIds)&&p.offerIds.length){s.offerIds=p.offerIds;s.offerFor=s.picks.length}ensureOffer(s);event(s,"Selección anulada: "+p.name);return}
 if(a.type==="finish"){if(s.status!=="ready")throw Error("Completa todas las plantillas primero");const win=s.teams.find(t=>t.name===a.winner);if(!win)throw Error("Selecciona campeón");const scores=trim(a.scores,160),mvp=s.teams.flatMap(t=>t.players).find(p=>p.id===a.mvp);const mean=t=>t.players.reduce((sum,p)=>sum+(p.elo||1000),0)/Math.max(1,t.players.length);const averages=s.teams.map(mean);const changes=[];for(let i=0;i<s.teams.length;i++){const t=s.teams[i],w=t===win;const others=averages.filter((_,j)=>i!==j);const expected=1/(1+Math.pow(10,(others.reduce((a,b)=>a+b,0)/others.length-averages[i])/400));const delta=Math.round(32*((w?1:0)-expected));for(const p of t.players){let q=s.rankings.find(x=>x.name.toLowerCase()===p.name.toLowerCase());if(!q){q={...p,elo:1000,wins:0,losses:0,titles:0,mvp:0};s.rankings.push(q)}q.elo=Math.max(100,q.elo+delta);q.wins=(q.wins||0)+(w?1:0);q.losses=(q.losses||0)+(w?0:1);q.titles=(q.titles||0)+(w?1:0);q.mvp=(q.mvp||0)+(mvp?.id===p.id?1:0);q.positions=p.positions;changes.push({name:p.name,delta,elo:q.elo})}}
 s.history.unshift({edition:s.edition,title:s.title,date:new Date().toISOString(),winner:win.name,teams:s.teams.map(({captainHash,...t})=>t),scores,mvp:mvp?.name||"",changes});s.edition++;s.status="closed";delete s.lastTwitchCommands;s.players=[];s.picks=[];clearOffer(s);delete s.draftOrder;s.deadline=null;s.teams.forEach(t=>{t.players=[];delete t.lineup;clearCaptain(t)});event(s,"Edición finalizada. Campeón: "+win.name);return}
 throw Error("Acción inválida")}
async function state(env){const table=env.DEMO_MODE?"draft_demo_state":"draft_state";if(env.DEMO_MODE)await env.DB.prepare("CREATE TABLE IF NOT EXISTS draft_demo_state (id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER NOT NULL DEFAULT 0,data TEXT NOT NULL)").run();let row=await env.DB.prepare("SELECT version,data FROM "+table+" WHERE id=1").first();if(!row){await env.DB.prepare("INSERT OR IGNORE INTO "+table+" (id,version,data) VALUES (1,0,?)").bind(JSON.stringify(env.DEMO_MODE?demoInitial():initial())).run();row=await env.DB.prepare("SELECT version,data FROM "+table+" WHERE id=1").first()}const s=normalize(JSON.parse(row.data));s.version=row.version;return s}
async function save(env,s){const result=await env.DB.prepare("UPDATE "+(env.DEMO_MODE?"draft_demo_state":"draft_state")+" SET version=version+1,data=? WHERE id=1 AND version=?").bind(JSON.stringify(s),s.version).run();if(!result.meta.changes)return false;s.version++;return true}
async function liveState(env){for(let i=0;i<4;i++){const s=await state(env);let changed=(!env.DEMO_MODE&&mergeAdminDraftEntries(s));if(ensureOffer(s))changed=true;if(s.status==="live"&&s.autoPick&&s.deadline&&s.deadline<Date.now()){const p=autoCandidate(s);if(p){pick(s,p,"Tiempo agotado");changed=true}}if(!changed||await save(env,s))return s}return state(env)}
function twitchPositions(raw){const map={portero:"POR",defensa:"DFC",medio:"MC",carr:"LAT",carrilero:"LAT",dc:"DC",dfc:"DFC",mc:"MC",mcd:"MC",lat:"LAT"};const tokens=String(raw||"").trim().toLowerCase().split(/[ ,/]+/).filter(Boolean);if(!tokens.length||tokens.length>2||tokens.some(x=>!map[x]))return [];return [...new Set(tokens.map(x=>map[x]))]}
const twitchClientId=env=>env.TWITCH_CLIENT_ID||"";
async function twitchEventSecret(env){await accountSchema(env);let row=await env.DB.prepare("SELECT event_secret FROM draft_twitch_private WHERE id=1").first();if(row)return row.event_secret;const configured=env.TWITCH_EVENT_SECRET;const secret=typeof configured==="string"&&configured.length>=10&&configured.length<=100&&configured!==twitchClientId(env)?configured:randomHex(32);await env.DB.prepare("INSERT OR IGNORE INTO draft_twitch_private (id,event_secret) VALUES (1,?)").bind(secret).run();row=await env.DB.prepare("SELECT event_secret FROM draft_twitch_private WHERE id=1").first();return row.event_secret}
async function twitchConfig(env){if(env.TWITCH_BROADCASTER_ID&&env.TWITCH_BOT_ID)return {broadcaster:env.TWITCH_BROADCASTER_ID,bot:env.TWITCH_BOT_ID,login:"",status:"external"};await accountSchema(env);return await env.DB.prepare("SELECT broadcaster,bot,login,status FROM draft_twitch_config WHERE id=1").first()}
async function twitchRemote(env,conf,origin){if(!env.TWITCH_CLIENT_SECRET||!twitchClientId(env))return "missing_secret";if(!conf)return "not_configured";try{const token=await twitchToken(env);let cursor="";for(let i=0;i<5;i++){const q=new URLSearchParams({type:"channel.chat.message"});if(cursor)q.set("after",cursor);const r=await fetch("https://api.twitch.tv/helix/eventsub/subscriptions?"+q,{headers:{Authorization:"Bearer "+token,"Client-Id":twitchClientId(env)},signal:AbortSignal.timeout(6000)});if(!r.ok)return "api_error_"+r.status;const j=await r.json();const matches=(j.data||[]).filter(x=>x.condition?.broadcaster_user_id===conf.broadcaster&&x.condition?.user_id===conf.bot&&x.transport?.callback===origin+"/draft/api/twitch/eventsub");if(matches.length)return matches.find(x=>x.status==="enabled")?.status||matches[0].status;cursor=j.pagination?.cursor;if(!cursor)return "no_subscription"}return "unknown"}catch{return "api_error"}}
// A verified EventSub webhook survives page closes and server restarts. The cron
// only repairs a lost subscription for a previously authorized channel; never
// replaces a healthy webhook, or tries to bypass a revocation of OAuth consent.
async function maintainTwitch(env){
 if(!env.DB||!env.TWITCH_CLIENT_SECRET||!twitchClientId(env))return "not_configured";
 const origin=String(env.TWITCH_PUBLIC_ORIGIN||"").replace(/\/$/,"");
 if(!/^https:\/\/[a-z0-9.-]+$/i.test(origin))return "invalid_origin";
 const conf=await twitchConfig(env);if(!conf||!["enabled","external","pending"].includes(conf.status))return "authorization_required";
 const remote=await twitchRemote(env,conf,origin);
 if(remote==="enabled"){if(conf.status!=="external"&&conf.status!=="enabled")await env.DB.prepare("UPDATE draft_twitch_config SET status='enabled' WHERE id=1").run();return "enabled"}
 if(remote!=="no_subscription")return remote;
 try {
  const app=await twitchToken(env);
  const sub=await fetch("https://api.twitch.tv/helix/eventsub/subscriptions",{method:"POST",headers:{Authorization:"Bearer "+app,"Client-Id":twitchClientId(env),"Content-Type":"application/json"},body:JSON.stringify({type:"channel.chat.message",version:"1",condition:{broadcaster_user_id:conf.broadcaster,user_id:conf.bot},transport:{method:"webhook",callback:origin+"/draft/api/twitch/eventsub",secret:await twitchEventSecret(env)}}),signal:AbortSignal.timeout(7000)});
  if(sub.ok){if(conf.status!=="external")await env.DB.prepare("UPDATE draft_twitch_config SET status='pending' WHERE id=1").run();return "pending"}
  if(sub.status===401||sub.status===403){if(conf.status!=="external")await env.DB.prepare("UPDATE draft_twitch_config SET status='authorization_required' WHERE id=1").run();return "authorization_required"}
  return sub.status===409?"already_exists":"retry_later";
 }catch{return "retry_later"}
}
function draftLink(env,origin){try{const u=new URL(env.DRAFT_PUBLIC_URL||origin+"/#draft");if(u.protocol==="https:"&&!u.username&&!u.password)return u.href}catch{}return origin+"/#draft"}
async function setupTwitch(req,env){const s=await state(env);if((await auth(req,env,s)).role!=="admin")return json({error:"Acceso de administración requerido"},403);if(!env.TWITCH_CLIENT_SECRET||!twitchClientId(env))return json({error:"Configura DRAFT_TWITCH_CLIENT_ID y DRAFT_TWITCH_CLIENT_SECRET en Northflank."},400);await accountSchema(env);const config=await twitchConfig(env);if(config){const remote=await twitchRemote(env,config,new URL(req.url).origin);if(remote==="enabled")return json({error:"El canal ya tiene una suscripción de chat activa."},409);if(remote==="webhook_callback_verification_pending")return json({error:"Twitch está verificando el webhook. Comprueba la conexión en unos segundos."},409)}const a=await req.json();const expected=String(a.channel||"").trim().toLowerCase();if(!/^[a-z0-9_]{3,25}$/.test(expected))throw Error("Introduce el usuario exacto del canal de Twitch");const origin=new URL(req.url).origin,redirect=origin+"/draft/api/twitch/callback";const token=randomHex(32);await env.DB.prepare("INSERT INTO draft_twitch_oauth (state_hash,expected,redirect,expires_at) VALUES (?,?,?,?)").bind(await digest(token),expected,redirect,Date.now()+600000).run();const q=new URLSearchParams({client_id:twitchClientId(env),redirect_uri:redirect,response_type:"code",scope:"user:read:chat user:write:chat user:bot channel:bot",state:token,force_verify:"true"});return json({url:"https://id.twitch.tv/oauth2/authorize?"+q})}
async function twitchCallback(req,env){await accountSchema(env);const u=new URL(req.url),token=u.searchParams.get("state")||"",code=u.searchParams.get("code")||"";if(!/^[a-f0-9]{64}$/.test(token)||!code)return new Response("No se ha autorizado Twitch. Vuelve a Gestión.",{status:400});const record=await env.DB.prepare("DELETE FROM draft_twitch_oauth WHERE state_hash=? AND expires_at>? RETURNING expected,redirect").bind(await digest(token),Date.now()).first();if(!record)return new Response("Autorización caducada. Vuelve a Gestión.",{status:400});
 const r=await fetch("https://id.twitch.tv/oauth2/token",{method:"POST",signal:AbortSignal.timeout(6000),body:new URLSearchParams({client_id:twitchClientId(env),client_secret:env.TWITCH_CLIENT_SECRET,code,grant_type:"authorization_code",redirect_uri:record.redirect})});const j=await r.json();if(!r.ok||!j.access_token)return new Response("No se pudo completar OAuth de Twitch.",{status:400});const validation=await fetch("https://id.twitch.tv/oauth2/validate",{signal:AbortSignal.timeout(6000),headers:{Authorization:"OAuth "+j.access_token}});const v=await validation.json();if(!validation.ok||v.login!==record.expected||v.client_id!==twitchClientId(env)||!v.user_id)return new Response("La cuenta de Twitch no coincide con el canal indicado.",{status:400});
 await env.DB.prepare("INSERT INTO draft_twitch_config(id,broadcaster,bot,login,status) VALUES(1,?,?,?,'pending') ON CONFLICT(id) DO UPDATE SET broadcaster=excluded.broadcaster,bot=excluded.bot,login=excluded.login,status='pending'").bind(v.user_id,v.user_id,v.login).run();
 await twitchEventSecret(env); // Register after the committed configuration is visible to callbacks.
 return Response.redirect(new URL("/admin/draft",req.url),303)}

let botToken=null;
async function twitchToken(env){if(botToken&&botToken.until>Date.now())return botToken.token;const r=await fetch("https://id.twitch.tv/oauth2/token",{method:"POST",signal:AbortSignal.timeout(6000),body:new URLSearchParams({client_id:twitchClientId(env),client_secret:env.TWITCH_CLIENT_SECRET,grant_type:"client_credentials"})});const j=await r.json();if(!r.ok||!j.access_token)throw Error("No se pudo autenticar el bot de Twitch");botToken={token:j.access_token,until:Date.now()+Math.max(30,j.expires_in-60)*1000};return botToken.token}
async function twitchReply(env,event,message,bot){if(!twitchClientId(env)||!env.TWITCH_CLIENT_SECRET||!bot)return;const t=await twitchToken(env);const r=await fetch("https://api.twitch.tv/helix/chat/messages",{method:"POST",signal:AbortSignal.timeout(6000),headers:{Authorization:"Bearer "+t,"Client-Id":twitchClientId(env),"Content-Type":"application/json"},body:JSON.stringify({broadcaster_id:event.broadcaster_user_id,sender_id:bot,message:message.slice(0,490),reply_parent_message_id:event.message_id})});const j=await r.json();if(!r.ok||j.data?.[0]?.is_sent===false)throw Error("Twitch rechazó la respuesta del bot")}
async function announceOpen(env,origin){try{if(!env.TWITCH_CLIENT_SECRET)return "not_configured";const conf=await twitchConfig(env);if(!conf||!["enabled","external"].includes(conf.status))return "not_configured";const token=await twitchToken(env);const r=await fetch("https://api.twitch.tv/helix/chat/messages",{method:"POST",headers:{Authorization:"Bearer "+token,"Client-Id":twitchClientId(env),"Content-Type":"application/json"},body:JSON.stringify({broadcaster_id:conf.broadcaster,sender_id:conf.bot,message:"🟢 Draft abierto | Apúntate aquí: "+draftLink(env,origin)+" | !entrar portero, !entrar defensa, !entrar medio, !entrar carr, !entrar dc"}),signal:AbortSignal.timeout(7000)});const j=await r.json();return r.ok&&j.data?.[0]?.is_sent===true?"sent":"failed"}catch{return "failed"}}
async function twitchStatus(req,env){if((await auth(req,env,await state(env))).role!=="admin")return json({error:"Acceso de administración requerido"},403);await accountSchema(env);const conf=await twitchConfig(env),last=await env.DB.prepare("SELECT MAX(created_at) AS time FROM draft_twitch_events").first();const remote=await twitchRemote(env,conf,new URL(req.url).origin);if(remote==="enabled"&&conf?.status!=="external")await env.DB.prepare("UPDATE draft_twitch_config SET status='enabled' WHERE id=1").run();return json({secretConfigured:!!env.TWITCH_CLIENT_SECRET,channel:conf?.login||"",status:conf?.status||"not_configured",remoteStatus:remote,lastCommandAt:last?.time||null,draftStatus:(await state(env)).status})}
async function twitchHook(req,env,ctx){if(!env.TWITCH_CLIENT_SECRET&&!env.TWITCH_EVENT_SECRET)return new Response("Twitch no configurado",{status:503});const id=req.headers.get("Twitch-Eventsub-Message-Id"),ts=req.headers.get("Twitch-Eventsub-Message-Timestamp"),sig=req.headers.get("Twitch-Eventsub-Message-Signature"),type=req.headers.get("Twitch-Eventsub-Message-Type");if(!id||!ts||!sig||!Number.isFinite(Date.parse(ts))||Math.abs(Date.now()-Date.parse(ts))>600000)return new Response("Firma inválida",{status:403});const raw=await req.text();if(raw.length>64000)return new Response("Petición demasiado grande",{status:413});const k=await crypto.subtle.importKey("raw",enc.encode(await twitchEventSecret(env)),{name:"HMAC",hash:"SHA-256"},false,["sign"]);const expected="sha256="+hex(await crypto.subtle.sign("HMAC",k,enc.encode(id+ts+raw)));if(!same(expected,sig))return new Response("Firma inválida",{status:403});const j=JSON.parse(raw),conf=await twitchConfig(env);if(!conf||j.subscription?.condition?.broadcaster_user_id!==conf.broadcaster)return new Response("Canal inválido",{status:403});if(type==="webhook_callback_verification"){await env.DB.prepare("UPDATE draft_twitch_config SET status='enabled' WHERE id=1").run();return new Response(j.challenge,{headers:{"Content-Type":"text/plain"}})}if(type==="revocation"){const revoked=["authorization_revoked","user_removed","version_removed"].includes(j.subscription?.status);await env.DB.prepare("UPDATE draft_twitch_config SET status=? WHERE id=1").bind(revoked?"authorization_required":"enabled").run();return new Response(null,{status:204})}if(type!=="notification"||j.subscription?.type!=="channel.chat.message")return new Response(null,{status:204});const e=j.event;if(!e||e.broadcaster_user_id!==conf.broadcaster)return new Response(null,{status:204});const msg=String(e.message?.text||"").trim();const match=msg.match(/^!(draft|drab|entrar|salir|vincular)(?:\s+(.*))?$/i);if(!match)return new Response(null,{status:204});
 const handle=async()=>{await accountSchema(env);const record=await env.DB.prepare("INSERT OR IGNORE INTO draft_twitch_events (id,created_at) VALUES (?,?)").bind(id,Date.now()).run();if(!record.meta.changes)return;const origin=new URL(req.url).origin;const cmd=match[1].toLowerCase();if(cmd==="vincular"){const answer=await verifyTwitchLink(env,e,match[2]);await twitchReply(env,e,"@"+trim(e.chatter_user_login,40)+" "+answer,conf.bot);return}if(cmd==="draft"||cmd==="drab"){await twitchReply(env,e,"Los Intocables FC · Draft: "+draftLink(env,origin)+" | !entrar portero / defensa / medio / carr / dc (hasta dos posiciones, ej. !entrar medio dc) | !salir para cancelar.",conf.bot);return}
 const name=trim(e.chatter_user_login,40),identity=await twitchDraftIdentity(env,e);const ps=twitchPositions(match[2]);let answer="";
 if(cmd==="entrar"&&!ps.length)answer="Usa !entrar portero, !entrar defensa, !entrar medio, !entrar carr o !entrar dc. Puedes indicar dos posiciones (ej. !entrar medio dc). !draft para ver la web y !salir para cancelar.";
 else {for(let tries=0;tries<3;tries++){try{const s=await liveState(env);const at=Date.parse(ts),last=s.lastTwitchCommands?.[identity.id];if(last&&last>at){answer="Ya se ha procesado tu comando más reciente.";break}const previous=s.players.find(p=>ownsDraftEntry(identity,p));await mutate(s,{type:cmd==="salir"?"withdraw":"join",positions:ps},identity);s.lastTwitchCommands??={};s.lastTwitchCommands[identity.id]=at;const keys=Object.keys(s.lastTwitchCommands);if(keys.length>1024){keys.sort((a,b)=>s.lastTwitchCommands[a]-s.lastTwitchCommands[b]);for(const k of keys.slice(0,keys.length-1024))delete s.lastTwitchCommands[k]}if(await save(env,s)){answer=cmd==="salir"?"Has salido de la lista.":(previous?"Posiciones actualizadas: ":"Inscripción guardada: ")+ps.join(" / ")+(s.players.find(p=>ownsDraftEntry(identity,p))?.approved===false?" · pendiente de aprobación.":".");break}}catch(err){answer=err.message;break}}if(!answer)answer="La lista ha cambiado. Prueba de nuevo."}
 await twitchReply(env,e,"@"+name+" "+answer,conf.bot)};
 if(ctx?.waitUntil)ctx.waitUntil(handle().catch(err=>console.error("Twitch draft:",err.message)));else await handle();return new Response(null,{status:204})}

const INTOS_PACK_COST=100,INTOS_DAILY=250,INTOS_BETS=[10,25,50];
const intosDay=()=>new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Madrid",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
const initialWallet=()=>({balance:500,day:"",dailyClaim:"",spins:0,packs:0,cards:{},equipped:"",recent:[]});
function randomBelow(n){const limit=2**32-(2**32%n),a=new Uint32Array(1);do{crypto.getRandomValues(a)}while(a[0]>=limit);return a[0]%n}
const redNumbers=new Set([1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]);
const intosTiers=[
 {rarity:"Común",effect:"common",weight:60,titles:["Canterano","Muro","Motor del equipo","Pase seguro","El revulsivo","Luchador"]},
 {rarity:"Rara",effect:"rare",weight:28,titles:["Francotirador","El estratega","Guante de seda","El guardián","Duelo ganador","Asistente de lujo"]},
 {rarity:"Épica",effect:"epic",weight:10,titles:["Comandante","Puro talento","Cazagoles","Arquitecto del juego","Muralla impenetrable"]},
 {rarity:"Legendaria",effect:"legendary",weight:2,titles:["El Intocable","Rey del área","Leyenda del club","Maestro absoluto"]}
];
const legacyTitles={"Cantera":{rarity:"Común",effect:"common"},"Primera división":{rarity:"Rara",effect:"rare"},"Capitán de oro":{rarity:"Épica",effect:"epic"},"Leyenda Intocable":{rarity:"Legendaria",effect:"legendary"}};
function titleInfo(name){const tier=intosTiers.find(t=>t.titles.includes(name));return tier?{name,rarity:tier.rarity,effect:tier.effect}:Object.hasOwn(legacyTitles,name)?{name,...legacyTitles[name]}:null}
function equippedTitle(w){return w.equipped&&Object.hasOwn(w.cards||{},w.equipped)&&w.cards[w.equipped]>0?titleInfo(w.equipped):null}
function rouletteRule(choice){
 if(typeof choice!=="string")return null;
 const colors={red:{label:"Rojo",payout:2,test:n=>redNumbers.has(n)},black:{label:"Negro",payout:2,test:n=>n!==0&&!redNumbers.has(n)},green:{label:"Cero",payout:36,test:n=>n===0},even:{label:"Par",payout:2,test:n=>n!==0&&n%2===0},odd:{label:"Impar",payout:2,test:n=>n%2===1},low:{label:"1–18",payout:2,test:n=>n>=1&&n<=18},high:{label:"19–36",payout:2,test:n=>n>=19&&n<=36}};
 if(Object.hasOwn(colors,choice))return colors[choice];
 let m=choice.match(/^number:(0|[1-9]|[12][0-9]|3[0-6])$/);if(m){const value=Number(m[1]);return {label:"Pleno "+value,payout:36,test:n=>n===value}}
 m=choice.match(/^dozen:([1-3])$/);if(m){const k=Number(m[1]);return {label:"Docena "+k,payout:3,test:n=>n>=(k-1)*12+1&&n<=k*12}}
 m=choice.match(/^column:([1-3])$/);if(m){const k=Number(m[1]);return {label:"Columna "+k,payout:3,test:n=>n!==0&&(n-1)%3+1===k}}
 return null
}
function intosView(w){return {balance:w.balance,day:w.day,dailyAvailable:w.dailyClaim!==intosDay(),spins:w.day===intosDay()?w.spins:0,packs:w.day===intosDay()?w.packs:0,cards:w.cards,inventory:Object.entries(w.cards||{}).map(([name,count])=>({...titleInfo(name),name,count})).filter(x=>x.effect),equipped:equippedTitle(w),recent:w.recent.slice(0,10).map(({id,actorId,...x})=>x)}}
function applyIntos(w,a,draw=randomBelow,day=intosDay()){
 if(w.day!==day){w.day=day;w.spins=0;w.packs=0}
 if(w.recent.some(r=>r.id===a.id))return w.recent.find(r=>r.id===a.id);
 let result;
 if(a.type==="daily"){if(w.dailyClaim===day)throw Error("Ya has recogido los INTOS de hoy");w.dailyClaim=day;w.balance+=INTOS_DAILY;result={type:"daily",delta:INTOS_DAILY,label:"INTOS diarios"}}
 else if(a.type==="spin"){const bet=a.bet,choice=a.wager??a.color,rule=rouletteRule(choice);if(!INTOS_BETS.includes(bet)||!rule)throw Error("Elige una apuesta y cantidad válidas");if(w.spins>=10)throw Error("Límite diario: 10 tiradas");if(w.balance<bet)throw Error("No tienes suficientes INTOS");const number=draw(37),landed=number===0?"green":redNumbers.has(number)?"red":"black",payout=rule.test(number)?bet*rule.payout:0;w.balance+=payout-bet;w.spins++;result={type:"spin",delta:payout-bet,number,color:landed,choice,bet,payout,wagerLabel:rule.label,label:"Ruleta · "+number+" · "+rule.label}}
 else if(a.type==="pack"){if(w.packs>=5)throw Error("Límite diario: 5 sobres");if(w.balance<INTOS_PACK_COST)throw Error("No tienes suficientes INTOS");let v=draw(100);const tier=intosTiers.find(t=>(v-=t.weight)<0),name=tier.titles[draw(tier.titles.length)];w.balance-=INTOS_PACK_COST;w.packs++;w.cards[name]=(w.cards[name]||0)+1;result={type:"pack",delta:-INTOS_PACK_COST,card:name,rarity:tier.rarity,effect:tier.effect,label:"Sobre · "+name}}
 else if(a.type==="equip"){const name=a.title;if(typeof name!=="string"||name.length>60||name&&(!Object.hasOwn(w.cards||{},name)||w.cards[name]<1||!titleInfo(name)))throw Error("Ese título no está en tu inventario");w.equipped=name;result={type:"equip",delta:0,label:name?"Título equipado · "+name:"Título retirado"}}
 else throw Error("Acción inválida");
 result={...result,id:a.id,time:Date.now()};w.recent.unshift(result);w.recent=w.recent.slice(0,64);return result
}
async function intosApi(req,env){
 const origin=req.headers.get("origin");if(origin&&origin!==new URL(req.url).origin)return json({error:"Origen inválido"},403);
 const me=await accountIdentity(req,env);if(!me)return json({error:"Inicia sesión con tu perfil"},401);if(!me.adultConfirmed)return json({error:"Confirma tu mayoría de edad en Mi perfil"},403);
 await accountSchema(env);
 await env.DB.prepare("INSERT OR IGNORE INTO draft_intos_wallets(account_id,data) VALUES (?,?)").bind(me.id,JSON.stringify(initialWallet())).run();
 const read=()=>env.DB.prepare("SELECT version,data FROM draft_intos_wallets WHERE account_id=?").bind(me.id).first();
 if(req.method==="GET"){const row=await read();return json(intosView(JSON.parse(row.data)))}
 if(req.method!=="POST")return json({error:"Método inválido"},405);
 if(Number(req.headers.get("content-length"))>10000)return json({error:"Petición demasiado grande"},413);
 const a=await req.json();if(!/^[a-zA-Z0-9-]{16,80}$/.test(a.id||""))throw Error("Identificador de acción inválido");
 for(let i=0;i<5;i++){const row=await read(),w=JSON.parse(row.data),previous=w.recent.find(r=>r.id===a.id);
 if(previous)return json({wallet:intosView(w),result:previous});
 const result=applyIntos(w,a);const saved=await env.DB.prepare("UPDATE draft_intos_wallets SET version=version+1,data=? WHERE account_id=? AND version=?").bind(JSON.stringify(w),me.id,row.version).run();if(saved.meta.changes)return json({wallet:intosView(w),result})}
 return json({error:"El saldo ha cambiado. Vuelve a intentarlo."},409)
}
async function intosAdminApi(req,env){
 const origin=req.headers.get("origin");if(origin&&origin!==new URL(req.url).origin)return json({error:"Origen inválido"},403);
 const key=req.headers.get("authorization")?.replace(/^Bearer /,"")||"";
 if(!(await adminSession(req,env))&&!(key&&env.ADMIN_KEY&&same(key,env.ADMIN_KEY)))return json({error:"Acceso de administración requerido"},403);
 const actor=await ensureAdminPlayer(env);
 if(req.method==="GET"){
  if(env.NORTHFLANK_MODE)for(const name of env.NORTHFLANK_USERS||[])await northflankAccount(env,name);
  const url=new URL(req.url),q=trim(url.searchParams.get("q"),100).toLowerCase(),id=trim(url.searchParams.get("account"),100);
  const rows=await env.DB.prepare("SELECT a.id,a.name,m.chat_name,m.linked_ea,COALESCE(m.adult_confirmed,0) adult_confirmed,w.data FROM draft_accounts a LEFT JOIN draft_account_meta m ON m.account_id=a.id LEFT JOIN draft_intos_wallets w ON w.account_id=a.id WHERE "+(env.NORTHFLANK_MODE?"(a.id LIKE 'nf:%' OR a.id='li-admin-player') AND ":"")+"(?='' OR instr(lower(a.name),?)>0 OR instr(lower(COALESCE(m.chat_name,'')),?)>0 OR instr(lower(COALESCE(m.linked_ea,'')),?)>0) ORDER BY lower(a.name) LIMIT 201").bind(q,q,q,q).all();
  const ledger=await env.DB.prepare("SELECT l.account_id,a.name,l.request_id,l.mode,l.amount,l.delta,l.balance_before,l.balance_after,l.reason,l.created_at FROM draft_intos_adjustments l JOIN draft_accounts a ON a.id=l.account_id WHERE (?='' OR l.account_id=?) ORDER BY l.created_at DESC LIMIT 50").bind(id,id).all();
  return json({accounts:rows.results.slice(0,200).map(({data,...a})=>({...a,balance:data?JSON.parse(data).balance:initialWallet().balance})),more:rows.results.length>200,adjustments:ledger.results});
 }
 if(req.method!=="POST")return json({error:"Método inválido"},405);
 if(Number(req.headers.get("content-length"))>10000)return json({error:"Petición demasiado grande"},413);
 const a=await req.json(),id=trim(a.accountId,100),reason=trim(a.reason,140),mode=a.mode,amount=a.amount;
 if(!id||!reason||!["add","remove","set"].includes(mode)||!Number.isSafeInteger(amount)||amount<0||amount>1000000000||(mode!=="set"&&amount===0)||!(/^[a-zA-Z0-9-]{16,80}$/.test(a.id||"")))throw Error("Jugador, operación, cantidad o motivo inválido");
 if(env.NORTHFLANK_MODE&&!id.startsWith("nf:")&&id!==ADMIN_PLAYER_ID)return json({error:"Cuenta no vinculada al club"},404);
 const target=await env.DB.prepare("SELECT id,name FROM draft_accounts WHERE id=?").bind(id).first();if(!target)return json({error:"Jugador no encontrado"},404);
 await env.DB.prepare("INSERT OR IGNORE INTO draft_intos_wallets(account_id,data) VALUES (?,?)").bind(id,JSON.stringify(initialWallet())).run();
 const read=()=>env.DB.prepare("SELECT version,data FROM draft_intos_wallets WHERE account_id=?").bind(id).first();
 for(let i=0;i<5;i++){
  const row=await read(),w=JSON.parse(row.data);
  const previous=await env.DB.prepare("SELECT * FROM draft_intos_adjustments WHERE account_id=? AND request_id=?").bind(id,a.id).first();
  if(previous){if(previous.mode!==mode||previous.amount!==amount||previous.reason!==reason)return json({error:"Identificador de ajuste ya utilizado"},409);return json({balance:w.balance,adjustment:previous,replayed:true})}
  if(w.recent.some(r=>r.id===a.id))return json({error:"Identificador de operación ya utilizado"},409);
  const next=mode==="set"?amount:mode==="add"?w.balance+amount:w.balance-amount;
  if(!Number.isSafeInteger(next)||next<0||next>1000000000)throw Error("El saldo resultante debe estar entre 0 y 1.000.000.000 INTOS");
  const result={type:"admin",id:a.id,actorId:actor.id,mode,amount,delta:next-w.balance,reason,label:"Ajuste de administración · "+reason,time:Date.now()};
  w.balance=next;w.recent.unshift(result);w.recent=w.recent.slice(0,64);
  const saved=await env.DB.prepare("UPDATE draft_intos_wallets SET version=version+1,data=? WHERE account_id=? AND version=?").bind(JSON.stringify(w),id,row.version).run();
  if(saved.meta.changes)return json({balance:next,adjustment:result});
 }
 return json({error:"El saldo ha cambiado. Vuelve a intentarlo."},409)
}
async function publicDraftState(env,s){
 const safe=publicState(s);if(env.DEMO_MODE)return safe;
 const ids=[...new Set(s.players.map(p=>p.accountId).filter(Boolean))];if(!ids.length)return safe;
 await accountSchema(env);const titles=new Map();
 for(let i=0;i<ids.length;i+=75){const batch=ids.slice(i,i+75);const rows=await env.DB.prepare("SELECT account_id,data FROM draft_intos_wallets WHERE account_id IN ("+batch.map(()=>"?").join(",")+")").bind(...batch).all();for(const row of rows.results){const title=equippedTitle(JSON.parse(row.data));if(title)titles.set(row.account_id,title)}}
 const byPlayer=new Map(s.players.map(p=>[p.id,titles.get(p.accountId)]));for(const p of [...safe.players,...safe.teams.flatMap(t=>t.players),...safe.picks]){const title=byPlayer.get(p.id);if(title)p.playerTitle=title;else delete p.playerTitle}
 safe.cosmeticsVersion=JSON.stringify([...byPlayer].filter(([,v])=>v).map(([id,v])=>[id,v.name]).sort());return safe
}
export default {async scheduled(_event,env,ctx){ctx.waitUntil(maintainTwitch(env).catch(()=> "retry_later"))},async fetch(req,env,ctx){const url=new URL(req.url);try{
 const demo=url.pathname==="/demo"||url.pathname.startsWith("/demo/");if(demo){url.pathname=url.pathname.slice(5)||"/";env={...env,DB:env.DB,DEMO_MODE:true};if(url.pathname.startsWith("/api/")&&!["/api/state","/api/session","/api/action"].includes(url.pathname))return json({error:"Ruta no disponible en la prueba"},404)}

 if(url.pathname==="/api/intos"&&!demo)return await intosApi(req,env);
 if(url.pathname==="/api/admin/intos"&&!demo)return await intosAdminApi(req,env);
 if(url.pathname==="/api/twitch/status"&&req.method==="GET")return await twitchStatus(req,env);
 if(url.pathname==="/api/twitch/setup"&&req.method==="POST"){if(req.headers.get("origin")&&req.headers.get("origin")!==url.origin)return json({error:"Origen inválido"},403);return await setupTwitch(req,env)}
 if(url.pathname==="/api/twitch/callback"&&req.method==="GET")return await twitchCallback(req,env);
 if(url.pathname==="/api/twitch/eventsub"&&req.method==="POST")return await twitchHook(req,env,ctx);
 if(url.pathname==="/api/state"&&req.method==="GET"){if(!env.DB)return json({error:"Base del Draft no disponible"},503);return json(await publicDraftState(env,await liveState(env)))}
 if(url.pathname==="/api/session"&&req.method==="GET"){const s=await state(env);return json(accountView(await auth(req,env,s),s))}
 if(url.pathname==="/api/admin/accounts"&&req.method==="GET")return await accountAdmin(req,env,true);
 if(url.pathname==="/api/admin/link"&&req.method==="POST")return await accountAdmin(req,env,false);
 if(url.pathname==="/api/admin/login"&&req.method==="POST")return await adminLogin(req,env);
 if(url.pathname.startsWith("/api/account/")&&req.method==="POST"){const action=url.pathname.split("/").pop();if(env.NORTHFLANK_MODE&&["register","login","logout"].includes(action))return json({error:"Usa la cuenta del club"},404);return await accounts(req,env,action)}
 if(url.pathname==="/api/action"&&req.method==="POST"){if(!env.DB)return json({error:"Base del Draft no disponible"},503);if(req.headers.get("origin")&&req.headers.get("origin")!==url.origin)return json({error:"Origen inválido"},403);if(Number(req.headers.get("content-length"))>10000)return json({error:"Petición demasiado grande"},413);const a=await req.json();const s=await liveState(env);const identity=await auth(req,env,s);if(demo){if(identity.role!=="admin")return json({error:"Solo administración puede gestionar la prueba"},403);if(a.type==="resetDemo"){const fresh=demoInitial();fresh.version=s.version;if(!await save(env,fresh))return json({error:"La prueba ha cambiado, inténtalo otra vez"},409);return json({state:publicState(fresh)})}if(["join","withdraw"].includes(a.type))return json({error:"La prueba utiliza únicamente jugadores ficticios"},403)}else if(a.type==="resetDemo")return json({error:"Disponible solo en la sala de prueba"},403);if(a.type==="join"&&["player","admin"].includes(identity.role)&&identity.id!==ADMIN_PLAYER_ID&&!identity.linkedEa){const claimed=await env.DB.prepare("SELECT account_id FROM draft_account_meta WHERE linked_ea=? COLLATE NOCASE AND account_id<>?").bind(identity.name,identity.id).first();if(claimed)throw Error("Este EA ID está vinculado a otra cuenta. Solicita tu vinculación desde Mi cuenta.")}const announce=!demo&&a.type==="open"&&s.status!=="open";if(!demo&&identity.role==="admin"&&["start","open","close","captain"].includes(a.type))await reconcileVerifiedEntries(env,s);const extra=await mutate(s,a,identity);if(!await save(env,s))return json({error:"Otro cambio llegó primero. Reintenta."},409);const announcement=announce?await announceOpen(env,url.origin):undefined;return json({state:await publicDraftState(env,s),...extra,announcement})}
 if(url.pathname!=="/"&&url.pathname!=="/index.html"&&url.pathname!=="/obs"&&url.pathname!=="/obs/")return new Response("No encontrado",{status:404});return new Response("No encontrado",{status:404})
 }catch(e){return json({error:url.pathname==="/api/state"?"No se pudo leer la base de datos":e.message},400)}}};

