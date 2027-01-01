const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),args:['--no-sandbox','--disable-dev-shm-usage',...(process.env.CHROMIUM_PATH?['--single-process']:[])]});
const page=await browser.newPage({viewport:{width:1440,height:1000}});
const state={version:1,status:'open',edition:1,title:'Draft de prueba',size:11,seconds:30,offerSize:5,teams:[{name:'Intocables Azul',players:[]},{name:'Intocables Oro',players:[]}],players:[{id:'one',name:'Jugador de prueba',positions:['DFC','MC'],elo:1000,platform:'PC',approved:true}],picks:[],history:[],deadline:null,rankings:[],approvalRequired:false,autoPick:false,scheduledAt:'',events:[]};
let calls=[];
await page.route('**/*',async r=>{
 const u=new URL(r.request().url());if(u.hostname!=='127.0.0.1')return r.abort();
 if(u.pathname==='/draft/app')return r.fulfill({contentType:'text/html',body:fs.readFileSync('dist/draft/index.html','utf8')});
 if(u.pathname.startsWith('/draft/api/')){calls.push(u.pathname);return r.fulfill({json:u.pathname.endsWith('/state')?state:{role:'guest'}})}
 if(u.pathname.startsWith('/api/'))return r.fulfill({json:u.pathname==='/api/auth/me'?{logged_in:false,is_admin:false}:{}});
 return r.continue();
});
await page.goto('http://127.0.0.1:4179/?page=draft');
await page.getByRole('heading',{name:'Draft Arena',exact:true}).waitFor();
const frame=page.frameLocator('iframe[title="Draft Arena de Los Intocables FC"]');
await frame.getByRole('heading',{name:'DRAFT ABIERTO'}).waitFor();
await frame.getByText('Jugador de prueba',{exact:true}).waitFor();
assert(calls.includes('/draft/api/state'));
await page.screenshot({path:'/tmp/club-draft-desktop.png'});
await frame.getByRole('link',{name:'Sala en directo',exact:true}).click();
await frame.getByRole('heading',{name:'Inscripción abierta',exact:true}).waitFor();
await frame.getByRole('link',{name:'Jugadores',exact:true}).click();
await frame.getByRole('heading',{name:'Jugadores del draft',exact:true}).waitFor();
await frame.getByRole('link',{name:'Ranking',exact:true}).click();
await frame.getByRole('heading',{name:'Ranking Elo',exact:true}).waitFor();
await frame.getByRole('link',{name:'Inicio',exact:true}).click();
await page.setViewportSize({width:390,height:844});
await page.screenshot({path:'/tmp/club-draft-mobile.png'});
assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0);
const inner=page.frames().find(f=>f.url().includes('/draft/app'));
assert.equal(await inner.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0);
await browser.close();
console.log('PASS: integrated Draft, original routes, public state, navigation, responsive width');
})().catch(e=>{console.error(e);process.exit(1)});
