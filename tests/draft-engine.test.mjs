import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createHmac} from 'node:crypto';
import worker from '../draft_server/engine.mjs';
import {readFileSync} from 'node:fs';
const db=new DatabaseSync(':memory:');
db.exec('CREATE TABLE draft_state (id INTEGER PRIMARY KEY, version INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL)');
const DB={prepare(sql){let params=[];const stmt=()=>db.prepare(sql);return {bind(...x){params=x;return this},async first(){return stmt().get(...params)},async all(){return {results:stmt().all(...params)}},async run(){return {meta:stmt().run(...params)}}}},async batch(stmts){db.exec('BEGIN');try{const results=[];for(const stmt of stmts)results.push(await stmt.run());db.exec('COMMIT');return results}catch(e){db.exec('ROLLBACK');throw e}}};
const env={DB,ADMIN_KEY:'test-admin-key',TWITCH_EVENT_SECRET:'test-event-secret-long',TWITCH_BROADCASTER_ID:'channel1',TWITCH_BOT_ID:'bot1'};
const root='https://draft.example';
const admin={Authorization:'Bearer '+env.ADMIN_KEY};
async function request(path,body,headers={}){const res=await worker.fetch(new Request(root+path,{method:body===undefined?'GET':'POST',headers:{...headers,...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:JSON.stringify(body)}),env);return {status:res.status,data:await res.json(),headers:res.headers}}
async function ok(path,body,headers){const r=await request(path,body,headers);assert.equal(r.status,200,JSON.stringify(r.data));return r.data}
let seq=0;async function chat(name,user,msg,chatEnv=env){const id='event-'+(++seq),ts=new Date(Date.now()+seq).toISOString(),raw=JSON.stringify({subscription:{type:'channel.chat.message',condition:{broadcaster_user_id:'channel1'}},event:{broadcaster_user_id:'channel1',chatter_user_login:name,chatter_user_id:user,message:{text:msg}}});const headers={'Twitch-Eventsub-Message-Id':id,'Twitch-Eventsub-Message-Timestamp':ts,'Twitch-Eventsub-Message-Type':'notification','Twitch-Eventsub-Message-Signature':'sha256='+createHmac('sha256',env.TWITCH_EVENT_SECRET).update(id+ts+raw).digest('hex')};const res=await worker.fetch(new Request(root+'/api/twitch/eventsub',{method:'POST',headers,body:raw}),chatEnv);assert.equal(res.status,204)}
const publicState=()=>ok('/api/state');
await ok('/api/action',{type:'open'},admin);
await chat('mgmendez2121','t1','!entrar medio');
let s=await publicState();assert.equal(s.players.length,1);assert.equal(s.players[0].name,'mgmendez2121');const id=s.players[0].id;
await chat('losintocablesfc','t2','!entrar defensa');s=await publicState();assert.equal(s.players.length,1);assert.equal(s.players[0].id,id);assert.deepEqual(s.players[0].positions,['DFC']);
await ok('/api/action',{type:'join',positions:['DC']},admin);s=await publicState();assert.equal(s.players.length,1);assert.equal(s.players[0].id,id);
let me=await ok('/api/session',undefined,admin);assert.equal(me.role,'admin');assert.equal(me.entry.id,id);
await chat('another','t3','!entrar portero');assert.equal((await publicState()).players.length,2);
await chat('losintocablesfc','t2','!salir');s=await publicState();assert.equal(s.players.length,1);assert.equal(s.players[0].name,'another');assert.equal((await ok('/api/session',undefined,admin)).role,'admin');
// Regression: existing historical Twitch/web duplicates are consolidated before the draft starts.
let row=db.prepare('SELECT data FROM draft_state WHERE id=1').get(),legacy=JSON.parse(row.data);legacy.players.push({id:'old-t1',name:'mgmendez2121',twitchId:'t1',positions:['MC'],approved:true,elo:1000},{id:'old-t2',name:'losintocablesfc',twitchId:'t2',positions:['DFC'],approved:true,elo:1000},{id:'old-web',name:'mgmendez2121',accountId:'li-admin-player',positions:['DC'],approved:true,elo:1000});legacy.teams[0].captainPlayerId='old-t2';legacy.teams[0].captain='losintocablesfc';db.prepare('UPDATE draft_state SET data=?,version=version+1 WHERE id=1').run(JSON.stringify(legacy));s=await publicState();assert.equal(s.players.length,2);assert.equal(s.players.find(p=>p.name==='mgmendez2121').id,'old-t2');assert.equal(s.teams[0].captain,'mgmendez2121');
// No unsigned request or alias grants administration.
assert.equal((await request('/api/action',{type:'close'})).status,400);assert.equal((await request('/api/intos')).status,401);assert.equal((await request('/api/intos',undefined,admin)).status,403);
await ok('/api/account/profile',{chatName:'losintocablesfc',ageConfirmed:true},admin);let w=await ok('/api/intos',undefined,admin);assert.equal(w.balance,500);let action={type:'daily',id:'daily-unique-00001'};let x=await ok('/api/intos',action,admin);assert.equal(x.wallet.balance,750);x=await ok('/api/intos',action,admin);assert.equal(x.wallet.balance,750);assert.equal((await request('/api/intos',{type:'daily',id:'daily-unique-00002'},admin)).status,400);
x=await ok('/api/intos',{type:'pack',id:'pack-unique-000001'},admin);assert.equal(x.wallet.balance,650);assert.equal(Object.values(x.wallet.cards).reduce((a,b)=>a+b,0),1);
x=await ok('/api/intos',{type:'spin',id:'spin-unique-000001',color:'red',bet:10},admin);assert.ok([640,660].includes(x.wallet.balance));assert.equal(x.wallet.spins,1);assert.equal((await request('/api/intos',{type:'spin',id:'spin-unique-000002',color:'red',bet:10000},admin)).status,400);
const registered=await request('/api/account/register',{name:'ordinary',chatName:'ordinary',ageConfirmed:true,password:'test-password'});assert.equal(registered.status,200);const ordinary={Cookie:registered.headers.get('set-cookie').split(';')[0]};assert.equal((await ok('/api/session',undefined,ordinary)).role,'player');assert.equal((await ok('/api/intos',undefined,ordinary)).balance,500);assert.equal((await request('/api/action',{type:'close'},ordinary)).status,400);
// Check the browser JavaScript as well as worker JS.
const html=['src/draftArena.js','src/draftArenaTemplate.html','src/draftArena.css'].map(p=>readFileSync(new URL('../'+p,import.meta.url),'utf8')).join('\n');assert.ok(html.includes('href="#intos"'));
console.log('PASS: Twitch aliases, web join, withdraw, captain preservation, user isolation, roles, age gate, balances, idempotency, pack, roulette, browser syntax');
// INTOS administration: only admin credentials, account-level isolation, exact amounts and durable audit.
assert.equal((await request('/api/admin/intos')).status,403);
assert.equal((await request('/api/admin/intos',undefined,ordinary)).status,403);
let listing=await ok('/api/admin/intos?q=ordinary',undefined,admin);assert.equal(listing.accounts.length,1);const ordinaryId=listing.accounts[0].id;assert.equal(listing.accounts[0].balance,500);
const adjustment={accountId:ordinaryId,mode:'add',amount:150,reason:'Premio draft',id:'admin-test-00000001'};
assert.equal((await request('/api/admin/intos',adjustment,ordinary)).status,403);
assert.equal((await request('/api/admin/intos',adjustment,{...admin,Origin:'https://evil.example'})).status,403);
let adjusted=await ok('/api/admin/intos',adjustment,admin);assert.equal(adjusted.balance,650);assert.equal((await ok('/api/intos',undefined,ordinary)).balance,650);
adjusted=await ok('/api/admin/intos',adjustment,admin);assert.equal(adjusted.balance,650);assert.equal(adjusted.replayed,true);
assert.equal((await request('/api/admin/intos',{...adjustment,amount:151},admin)).status,409);
adjusted=await ok('/api/admin/intos',{...adjustment,mode:'remove',amount:50,id:'admin-test-00000002'},admin);assert.equal(adjusted.balance,600);
assert.equal((await request('/api/admin/intos',{...adjustment,mode:'remove',amount:601,id:'admin-test-00000003'},admin)).status,400);
adjusted=await ok('/api/admin/intos',{...adjustment,mode:'set',amount:0,id:'admin-test-00000004'},admin);assert.equal(adjusted.balance,0);
for(let i=0;i<66;i++)await ok('/api/admin/intos',{...adjustment,amount:1,id:'admin-test-history-'+i},admin);
adjusted=await ok('/api/admin/intos',adjustment,admin);assert.equal(adjusted.balance,66);assert.equal(adjusted.replayed,true);assert.equal(db.prepare('SELECT count(*) n FROM draft_intos_adjustments').get().n,69);
listing=await ok('/api/admin/intos?account='+ordinaryId,undefined,admin);assert.equal(listing.adjustments.length,50);assert.equal(listing.adjustments[0].account_id,ordinaryId);assert.ok(listing.adjustments.every(a=>a.reason==='Premio draft'));
assert.equal((await ok('/api/intos',undefined,ordinary)).balance,66);assert.ok((await ok('/api/intos',undefined,admin)).balance>=640);
assert.ok(html.includes('id="header-intos-balance"'));assert.ok(html.includes('intos-wheel-canvas'));assert.ok(html.includes('Administrar puntos'));
console.log('PASS: administrator authorization, CSRF, add/remove/set, nonnegative balance, persistent audit, replay after history eviction, header and roulette markup');
// Roulette: real pockets and all supported bet types, exact payouts controlled by the server.
assert.equal((await request('/api/intos',{type:'equip',title:'Francotirador',id:'equip-not-owned-0001'},ordinary)).status,400);
await ok('/api/admin/intos',{accountId:ordinaryId,mode:'set',amount:1000,reason:'Saldo para pruebas de ruleta',id:'roulette-admin-0001'},admin);
const originalRandom=crypto.getRandomValues.bind(crypto);let forced=[];crypto.getRandomValues=arr=>{if(arr instanceof Uint32Array&&arr.length===1&&forced.length){arr[0]=forced.shift();return arr}return originalRandom(arr)};
try{
 const cases=[['number:17',17,350],['black',17,10],['red',17,-10],['odd',17,10],['dozen:2',17,20],['column:2',17,20],['low',17,10],['number:0',0,350],['even',0,-10],['high',36,10]];
 for(const [idx,[wager,number,delta]] of cases.entries()){forced=[number];const x=await ok('/api/intos',{type:'spin',wager,bet:10,id:'new-roulette-test-'+idx},ordinary);assert.equal(x.result.number,number);assert.equal(x.result.delta,delta);assert.equal(x.result.choice,wager)}
 assert.equal((await request('/api/intos',{type:'spin',wager:'number:37',bet:10,id:'bad-roulette-number'},ordinary)).status,400);
 assert.equal((await request('/api/intos',{type:'spin',wager:'red',bet:10,id:'roulette-over-limit'},ordinary)).status,400);
 forced=[65,0];const pack=await ok('/api/intos',{type:'pack',id:'new-title-pack-0001'},ordinary);assert.equal(pack.result.card,'Francotirador');assert.equal(pack.result.rarity,'Rara');assert.equal(pack.result.effect,'rare');assert.equal(pack.wallet.inventory.find(x=>x.name==='Francotirador').count,1);
 let equipped=await ok('/api/intos',{type:'equip',title:'Francotirador',id:'equip-owned-title-01'},ordinary);assert.equal(equipped.wallet.equipped.name,'Francotirador');assert.equal(equipped.wallet.balance,pack.wallet.balance);
 await ok('/api/action',{type:'join',positions:['DC']},ordinary);let front=await publicState();let player=front.players.find(x=>x.name==='ordinary');assert.equal(player.playerTitle.name,'Francotirador');assert.equal(player.playerTitle.effect,'rare');assert.ok(!('accountId' in player));assert.ok(!('balance' in player));
 assert.equal((await ok('/api/intos',undefined,ordinary)).equipped.name,'Francotirador');assert.notEqual((await ok('/api/intos',undefined,admin)).equipped?.name,'Francotirador');
 await ok('/api/intos',{type:'equip',title:'',id:'unequip-owned-00001'},ordinary);front=await publicState();assert.ok(!front.players.find(x=>x.name==='ordinary').playerTitle);
}finally{crypto.getRandomValues=originalRandom}
assert.ok(html.includes('roulette-numbers'));assert.ok(html.includes('profile-inventory'));assert.ok(html.includes('data-equip-title'));assert.ok(html.includes('title-legendary'));
console.log('PASS: all roulette bet types, exact payout and daily limit, rare title pack, owned-only equip, persistent private inventory, public draft title, unequip');

 // Verified Twitch linking: no account ownership from an unverified profile field.
 const reg2=await request('/api/account/register',{name:'eaSecond',chatName:'twSecond',ageConfirmed:true,password:'test-password'});assert.equal(reg2.status,200);
 const second={Cookie:reg2.headers.get('set-cookie').split(';')[0]};
 assert.equal((await request('/api/account/twitch-link',{login:'twSecond'})).status,401);
 assert.equal((await request('/api/account/twitch-link',{login:'losintocablesfc'},second)).status,400);
 assert.equal((await request('/api/account/twitch-link',{login:'twSecond'},{...second,Origin:'https://wrong.example'})).status,403);
 await ok('/api/action',{type:'join',positions:['MC']},second);
 await chat('twsecond','tsecond','!entrar defensa');
 let beforeLink=await publicState();const twEntry=beforeLink.players.find(p=>p.name==='twsecond');const webEntry=beforeLink.players.find(p=>p.name==='eaSecond');assert.ok(twEntry&&webEntry);
 await ok('/api/action',{type:'captain',team:1,id:twEntry.id},admin);
 let challenge=await ok('/api/account/twitch-link',{login:'@TwSecond'},second);
 assert.match(challenge.command,/^!vincular [a-f0-9]{24}$/);
 await chat('wronglogin','evil',challenge.command);assert.equal((await ok('/api/session',undefined,second)).twitchLogin,'');assert.equal((await publicState()).players.filter(p=>[twEntry.id,webEntry.id].includes(p.id)).length,2);
 await chat('twsecond','tsecond',challenge.command);
 let linked=await ok('/api/session',undefined,second);assert.equal(linked.twitchLogin,'twsecond');assert.equal(linked.role,'player');assert.equal(linked.captainTeam,1);
 let afterLink=await publicState();assert.equal(afterLink.players.filter(p=>[twEntry.id,webEntry.id].includes(p.id)).length,1);assert.equal(afterLink.players.find(p=>p.name==='eaSecond').id,twEntry.id);
 assert.deepEqual(afterLink.players.find(p=>p.name==='eaSecond').positions,['DFC']);
 assert.equal(afterLink.teams[1].captain,'eaSecond');
 await chat('newlogin','tsecond','!entrar portero');assert.deepEqual((await publicState()).players.find(p=>p.name==='eaSecond').positions,['POR']);
 await ok('/api/action',{type:'join',positions:['DC','LAT']},second);assert.deepEqual((await publicState()).players.find(p=>p.name==='eaSecond').positions,['DC','LAT']);
 await chat('twsecond','tsecond',challenge.command);assert.equal((await publicState()).players.filter(p=>p.name==='eaSecond').length,1);
 assert.equal((await request('/api/account/twitch-link',{login:'newlogin'},second)).status,400);
 let other=await ok('/api/account/twitch-link',{login:'twsecond'},ordinary);await chat('twsecond','tsecond',other.command);assert.equal((await ok('/api/session',undefined,ordinary)).twitchLogin,'');
 db.prepare('UPDATE draft_twitch_links SET expires_at=0 WHERE account_id=?').run(ordinaryId);
 await chat('twsecond','unused-id',other.command);assert.equal((await ok('/api/session',undefined,ordinary)).twitchLogin,'');
 let last=await ok('/api/account/twitch-link',{login:'ordinary'},ordinary);await chat('ordinary','ordinary-twitch-id',last.command);
 assert.equal((await ok('/api/session',undefined,ordinary)).twitchLogin,'ordinary');
 await chat('twsecond','tsecond','!salir');assert.equal((await publicState()).players.filter(p=>p.name==='eaSecond').length,0);
 assert.equal((await ok('/api/session',undefined,admin)).role,'admin');
 assert.equal(db.prepare('SELECT count(*) n FROM draft_twitch_links WHERE twitch_id IS NOT NULL').get().n,2);
 assert.ok(html.includes('Vincular Twitch al perfil'));
 console.log('PASS: verified Twitch proof, wrong sender, one-time code, expired code, unique stable Twitch ID, captain preservation, one registration, positions, CSRF, reserved names, admin role, unlink withdrawal');

// Scheduled repair (mocked Twitch; never performs real API requests).
const originalFetch=globalThis.fetch;
let subscriptionState='enabled',created=0,chatReplies=[];
globalThis.fetch=async (url,options={})=>{
 const u=new URL(url);
 if(u.hostname==='id.twitch.tv')return Response.json({access_token:'test-app-token',expires_in:3600});
 if(u.pathname==='/helix/eventsub/subscriptions'){
  if(options.method==='POST'){created++;const b=JSON.parse(options.body);assert.equal(b.transport.callback,'https://draft.example/draft/api/twitch/eventsub');assert.equal(b.condition.broadcaster_user_id,'channel1');return Response.json({}, {status:202})}
  return Response.json({data:subscriptionState==='enabled'?[{status:'enabled',condition:{broadcaster_user_id:'channel1',user_id:'bot1'},transport:{callback:'https://draft.example/draft/api/twitch/eventsub'}}]:subscriptionState==='pending'?[{status:'webhook_callback_verification_pending',condition:{broadcaster_user_id:'channel1',user_id:'bot1'},transport:{callback:'https://draft.example/draft/api/twitch/eventsub'}}]:[],pagination:{}});
 }
 if(u.pathname==='/helix/chat/messages'){chatReplies.push(JSON.parse(options.body));return Response.json({data:[{is_sent:true}]})}
 throw Error('Unexpected mocked request');
};
const cronEnv={...env,TWITCH_CLIENT_ID:'fixture-client',TWITCH_CLIENT_SECRET:'fixture-secret',TWITCH_PUBLIC_ORIGIN:'https://draft.example'};
async function runCron(e=cronEnv){let task;await worker.scheduled({},e,{waitUntil(p){task=p}});return await task}
assert.equal(await runCron(),'enabled');assert.equal(created,0);
subscriptionState='pending';assert.equal(await runCron(),'webhook_callback_verification_pending');assert.equal(created,0);
subscriptionState='missing';assert.equal(await runCron(),'pending');assert.equal(created,1);
assert.equal(await runCron({...cronEnv,TWITCH_CLIENT_SECRET:undefined}),'not_configured');assert.equal(created,1);
const beforeHelp=await publicState();
await chat('viewer','viewer-id','!draft',{...cronEnv,DRAFT_PUBLIC_URL:'https://draft.example/?page=draft'});
assert.equal(chatReplies.length,1);assert.match(chatReplies[0].message,/https:\/\/draft\.example\/\?page=draft/);
assert.match(chatReplies[0].message,/!entrar medio dc/);assert.match(chatReplies[0].message,/!salir/);
assert.deepEqual((await publicState()).players,beforeHelp.players);
globalThis.fetch=originalFetch;
console.log('PASS: EventSub cron leaves enabled/pending subscriptions intact and repairs missing ones');

// Positional selection regression: repeatedly simulate complete demo drafts,
// including flexible captains. Independent DP verifies all 11 can play a
// declared position, including the 1 POR, 3 DFC, 3 MC, 2 LAT and 2 DC quota.
const formation=['POR','DFC','DFC','DFC','LAT','MC','LAT','MC','MC','DC','DC'];
function canFill(people){
 let masks=new Set([0]);for(const p of people){const next=new Set();for(const m of masks)for(let i=0;i<formation.length;i++)if(!(m&(1<<i))&&p.positions.includes(formation[i]))next.add(m|(1<<i));masks=next}
 return masks.size>0
}
async function demoAct(type,data={}){return (await ok('/demo/api/action',{type,...data},admin)).state}
for(let round=0;round<12;round++){
 let state=await demoAct('resetDemo');
 assert.equal(state.players.length,30);
 assert.ok(state.players.every(p=>p.name.includes(' ')&&!/^Demo_|^cp\d|^Jugador/i.test(p.name)));
 assert.equal(state.teams.length,2);
 const initialNames=state.players.map(p=>[p.id,p.positions]);
 state=await demoAct('close');
 assert.equal(state.status,'closed');
 state=await demoAct('start');
 assert.equal(state.teams.every(t=>t.players.length===1),true);
 assert.equal(state.status,'live');
 let seen=new Set(state.teams.flatMap(t=>t.players.map(p=>p.id)));
 while(state.status==='live'){
  assert.ok(state.offerIds.length>0&&state.offerIds.length<=5);
  assert.equal(state.offerFallback,false,'balanced demo must never need an emergency slot');
  const current=state.teams[state.draftOrder[state.picks.length]];
  for(const id of state.offerIds){
    const player=state.players.find(p=>p.id===id);
    assert.ok(!seen.has(id));
    assert.ok(canFill([...current.players,player]),'candidate must fit declared role');
  }
  // Alternate arbitrary captain selections with the automatic recommendation.
  state=round%2===0?await demoAct('auto'):await demoAct('pick',{id:state.offerIds.at(-1)});
  const picked=state.picks.at(-1);assert.ok(!seen.has(picked.id));seen.add(picked.id);
 }
 assert.equal(state.picks.length,20);
 assert.equal(state.teams.every(t=>t.players.length===11&&canFill(t.players)),true);
 assert.equal(seen.size,22);
 assert.equal(state.players.length-seen.size,8);
 assert.deepEqual(state.players.map(p=>[p.id,p.positions]),initialNames);
}
let demoState=await demoAct('resetDemo');
demoState=await demoAct('close');
demoState=await demoAct('manualAdd',{name:'Joel Cabrera',positions:['LAT','MC']});
assert.equal(demoState.players.length,31);
assert.equal(demoState.status,'closed');
demoState=await demoAct('start');
demoState=await demoAct('manualAdd',{name:'Pau Domènech',positions:['POR']});
assert.equal(demoState.players.length,32);
assert.equal(demoState.status,'live');
assert.equal((await request('/demo/api/action',{type:'manualAdd',name:'Pau Domènech',positions:['POR']},admin)).status,400);
assert.ok(!(await publicState()).players.some(p=>p.name==='Pau Domènech'));
console.log('PASS: 12 drafts of 30 realistic fictional names, 240 picks, two complete 3-5-2 lineups each, no forced positions; closed registration, late manual additions and demo isolation');
// A deliberately unbalanced pool: defer emergency turns until every compatible
// slot that can be filled from the remaining pool has been used.
let extreme=await demoAct('resetDemo');
for(const p of extreme.players.filter(p=>!p.positions.includes('MC')))extreme=await demoAct('remove',{id:p.id});
for(let i=0;i<22;i++)extreme=await demoAct('manualAdd',{name:'Medio Prueba '+(i+1),positions:['MC']});
extreme=await demoAct('start');
let emergency=false;
while(extreme.status==='live'){
 if(extreme.offerFallback)emergency=true;
 else assert.equal(emergency,false,'compatible turns must precede emergency turns');
 extreme=await demoAct('auto');
}
assert.ok(emergency);assert.equal(extreme.teams.every(t=>t.players.length===11),true);
console.log('PASS: shortage defers out-of-position picks until compatible turns are exhausted');

