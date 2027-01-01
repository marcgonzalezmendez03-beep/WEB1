// A local JSON-lines process, not an HTTP service. Only FastAPI can invoke it.
import {DatabaseSync} from 'node:sqlite';
import {createInterface} from 'node:readline';
import engine from './engine.mjs';
const dbPath=process.argv[2];
if(!dbPath)throw Error('Missing local Draft database path');
const key=process.env.DRAFT_INTERNAL_KEY;
if(!key||key.length<32)throw Error('Missing internal authorization key');
const origin=process.env.DRAFT_PUBLIC_ORIGIN||'https://p01--los-intocables-fc--rms4yk6fyczc.code.run';
function adapter(db){return {
  prepare(sql){let params=[];const stmt=()=>db.prepare(sql);return {bind(...x){params=x;return this},async first(){return stmt().get(...params)},async all(){return {results:stmt().all(...params)}},async run(){return {meta:stmt().run(...params)}}}},
  async batch(stmts){db.exec('BEGIN');try{const results=[];for(const stmt of stmts)results.push(await stmt.run());db.exec('COMMIT');return results}catch(e){db.exec('ROLLBACK');throw e}}
}}
const twitch={TWITCH_CLIENT_ID:process.env.DRAFT_TWITCH_CLIENT_ID,TWITCH_CLIENT_SECRET:process.env.DRAFT_TWITCH_CLIENT_SECRET,TWITCH_EVENT_SECRET:process.env.DRAFT_TWITCH_EVENT_SECRET,TWITCH_PUBLIC_ORIGIN:origin,DRAFT_PUBLIC_URL:origin+'/?page=draft'};
const input=createInterface({input:process.stdin,crlfDelay:Infinity});
// Never write diagnostics or credentials to stdout: one protocol response per line.
for await(const line of input){let db;try{
 const m=JSON.parse(line);db=new DatabaseSync(dbPath);db.exec('PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; CREATE TABLE IF NOT EXISTS draft_state (id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER NOT NULL DEFAULT 0,data TEXT NOT NULL)');
 const env={DB:adapter(db),ADMIN_KEY:key,...twitch};let result;
 env.NORTHFLANK_MODE=true;env.NORTHFLANK_USER=m.user||"";env.NORTHFLANK_USERS=m.users||[];
 if(m.operation==='maintain'){let job;await engine.scheduled({},env,{waitUntil(p){job=p}});result={status:200,body:JSON.stringify({result:await job}),headers:[],cookies:[]};}
 else {const h=new Headers(m.headers||{});if(m.admin)h.set('Authorization','Bearer '+key);const request=new Request(m.url,{method:m.method,headers:h,...(m.method==='POST'?{body:m.body||''}:{})});const res=await engine.fetch(request,env);result={status:res.status,body:await res.text(),headers:[...res.headers].filter(([k])=>k!=='set-cookie'),cookies:res.headers.getSetCookie()};}
 db.close();db=null;process.stdout.write(JSON.stringify(result)+'\n');
 }catch(error){try{db?.close()}catch{};process.stderr.write('Draft operation failed: '+(error?.name||'Error')+'\n');process.stdout.write(JSON.stringify({failed:true})+'\n');}
}
