// Run from the repository root: node tests/draft-obs.cjs
// Uses the real standalone draft renderer with an intercepted read-only API.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');
const source=fs.readFileSync('src/draftArena.js','utf8')
 .replace("import arenaCSS from './draftArena.css?inline';",'const arenaCSS='+JSON.stringify(fs.readFileSync('src/draftArena.css','utf8'))+';')
 .replace("import obsCSS from './draftObs.css?inline';",'const obsCSS='+JSON.stringify(fs.readFileSync('src/draftObs.css','utf8'))+';')
 .replace("import arenaMarkup from './draftArenaTemplate.html?raw';",'const arenaMarkup='+JSON.stringify(fs.readFileSync('src/draftArenaTemplate.html','utf8'))+';');
const players=Array.from({length:47},(_,i)=>({id:'player-'+i,name:'Jugador '+(i+1),positions:[['POR','DFC','MC','LAT','DC'][i%5],['DFC','MC','LAT','DC','POR'][i%5]],elo:1000,platform:'PC',approved:true}));
let state={version:1,status:'open',edition:5,title:'Draft Los Intocables',size:11,seconds:30,offerSize:5,teams:[{name:'Intocables Azul',players:[]},{name:'Intocables Oro',players:[]}],players,picks:[],history:[],deadline:null,rankings:[],events:[],offerIds:[]};
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:['--no-sandbox','--disable-dev-shm-usage']});
 try{
 const page=await browser.newPage({viewport:{width:1920,height:1080}});
 const errors=[],requests=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async r=>{
  const u=new URL(r.request().url());if(u.hostname!=='127.0.0.1')return r.abort();
  if(u.pathname==='/draft/obs'||u.pathname==='/draft/demo/obs')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#0b1425}</style><div id="draft-standalone"></div><script type="module">import{mountDraft}from"/draft-test.js";mountDraft(document.querySelector("#draft-standalone"),{standalone:true});</script>'});
  if(u.pathname==='/draft-test.js')return r.fulfill({contentType:'application/javascript',body:source});
  if(u.pathname==='/draft/crest.png')return r.fulfill({contentType:'image/png',body:fs.readFileSync('public/draft/crest.png')});
  if(u.pathname.includes('/api/')){requests.push([r.request().method(),u.pathname]);return r.fulfill({json:u.pathname.endsWith('/state')?state:{role:'guest'}})}
  return r.fulfill({status:404,body:''});
 });
 const url='http://127.0.0.1:4179/draft/obs';
 await page.goto(url);
 const body=page.locator('.obs-scroll-body'),header=page.locator('.obs-scroll-header');
 await page.getByRole('heading',{name:'Inscripción abierta',exact:true}).first().waitFor();
 await body.getByText('Jugador 47',{exact:true}).waitFor();
 assert(await body.evaluate(el=>el.scrollHeight>el.clientHeight),'content must scroll at 1080p');
 assert.equal(await page.locator('[data-act]').count(),0,'OBS is read-only');
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),1920);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollHeight),1080);
 await page.mouse.move(900,600);await page.mouse.wheel(0,480);await page.waitForFunction(()=>document.querySelector('#draft-standalone').shadowRoot.querySelector('.obs-scroll-body').scrollTop>100);
 assert((await header.boundingBox()).y<40,'header stays fixed');
 const afterWheel=await body.evaluate(el=>el.scrollTop);
 await page.mouse.move(1000,700);await page.mouse.down();await page.mouse.move(1000,450,{steps:10});await page.mouse.up();
 assert(await body.evaluate(el=>el.scrollTop)>afterWheel,'drag must scroll');
 // Use section buttons to jump and verify polling preserves the anchor.
 await page.getByRole('button',{name:'Equipos',exact:true}).click();
 await page.waitForTimeout(650);
 const top=await body.evaluate(el=>el.scrollTop);
 assert(top>0);
 const pinned=await body.evaluate(el=>el.querySelector('#obs-teams').getBoundingClientRect().top-el.getBoundingClientRect().top);
 state={...state,version:2,players:[...players,{id:'new',name:'Nuevo jugador',positions:['MC'],approved:true}]};
 await body.getByText('Nuevo jugador',{exact:true}).waitFor({timeout:8000});
 assert(Math.abs(await body.evaluate(el=>el.querySelector('#obs-teams').getBoundingClientRect().top-el.getBoundingClientRect().top)-pinned)<10,'preserve section position after state update');
 // Live picks update without losing scrolling or exposing pick buttons.
 state={...state,version:3,status:'live',deadline:Date.now()+30000,offerIds:players.slice(0,5).map(p=>p.id),picks:[{name:'Jugador 10',team:'Intocables Azul'}],teams:[{...state.teams[0],players:[players[9]]},state.teams[1]]};
 await page.getByRole('heading',{name:'Turno de Intocables Oro',exact:true}).waitFor({timeout:8000});
 await page.getByRole('button',{name:'Picks',exact:true}).click();await page.waitForTimeout(650);
 assert(await body.evaluate(el=>el.scrollTop)<2);
 assert.equal(await page.locator('.offer-card').count(),5);
 assert.equal(await page.locator('[data-act]').count(),0);
 assert.notEqual(await page.locator('#clock').textContent(),'--:--');
 if(process.env.OBS_SCREENSHOT)await page.screenshot({path:process.env.OBS_SCREENSHOT});
 // Pause timer then show all completed formations, with no automatic pagination.
 state={...state,version:4,status:'paused',remaining:18000};
 await page.getByRole('heading',{name:'Draft pausado',exact:true}).waitFor({timeout:8000});
 assert.equal(await page.locator('#clock').textContent(),'00:18');
 state={...state,version:5,status:'ready',teams:[{name:'Intocables Azul',players:players.slice(0,11)},{name:'Intocables Oro',players:players.slice(11,22)},{name:'Intocables Verde',players:players.slice(22,33)}]};
 await page.getByRole('button',{name:'Onces 3-5-2'}).waitFor({timeout:8000});
 await page.getByRole('button',{name:'Onces 3-5-2'}).click();await page.waitForTimeout(650);
 assert.equal(await page.locator('.obs-scroll-lineups .lineup-card').count(),3);
 assert.equal(await page.locator('.obs-scroll-lineups .lineup-player').count(),33);
 assert(await body.evaluate(el=>el.scrollTop)>0);
 // Compact mode still works with the previous fixed graphic.
 await page.goto(url+'?modo=compacto');
 await page.locator('.obs-show.obs-final').waitFor();
 assert.equal(await page.locator('.obs-scroll-body').count(),0);
 // Demo path retains its separate API and stays read-only.
 await page.goto('http://127.0.0.1:4179/draft/demo/obs');
 await page.locator('.obs-scroll-body').waitFor();
 assert(requests.some(([method,path])=>method==='GET'&&path==='/draft/demo/api/state'));
 assert(requests.every(([method])=>method==='GET'));
 assert.deepEqual(errors,[]);
 console.log('PASS: 1080p scroll, drag, fixed header, section navigation, polling anchor, picks, pause, lineups, compact mode and isolated read-only demo');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
