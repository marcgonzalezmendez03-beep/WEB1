import {portraitUrl,loadPortraits,paintPortrait} from './playerPortraits';
import {MediaStudio,ClipEditor} from './MediaStudio';
import {formationNames,formationRows,type Formation} from './formations';
import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';

import { SeasonReveal } from './SeasonReveal';
import { BroadcastStudio } from './BroadcastStudio';

type Page = 'media' | 'season' | 'broadcast' | 'videos' | 'inicio' | 'competiciones' | 'partidos' | 'plantilla' | 'clasificaciones' | 'alineacion';
type StandingsRow = {position?:string|number;team?:string;played?:string|number;won?:string|number;drawn?:string|number;lost?:string|number;gd?:string|number;points?:string|number};
type Competition = {id:string;name:string;status:string;message?:string;standings?:StandingsRow[];matches?:unknown[];updated_at?:string|null};
const links: {id:Page;name:string;description:string;number:string}[] = [
 {id:'competiciones',name:'Competiciones',description:'AFJ 4ª · VPG 5ª · Bronze Zero',number:'01'},
 {id:'partidos',name:'Partidos',description:'Calendario y resultados',number:'02'},
 {id:'plantilla',name:'Plantilla',description:'Conoce a nuestros jugadores',number:'03'},
 {id:'clasificaciones',name:'Clasificaciones',description:'Posiciones de las ligas',number:'04'},
 {id:'alineacion',name:'Alineación',description:'Crea tu once y cambia la formación',number:'05'},
 {id:'media',name:'Media Hub',description:'Estudio creativo · vídeo, gráficos y Twitch',number:'06'}
];
const initialPlayers=[['ADRIAN','POR','1'],['GERARD','POR','20'],['ADRIAN','DFC','14'],['ISMAEL','DFC','4'],['PARRITA','DFC','5'],['LITO','DFC','24'],['JONATHAN','CAD','23'],['JACK','CAD','99'],['PENSUKU','CAI','19'],['MANUEL','CAR','18'],['LOREN','MC','29'],['MARC','MC','21'],['ELLIOT','MCO','11'],['BRIAN','EI','10'],['ERIC','DC','12'],['SAUL','ED','33']];
function Standings({competition}:{competition:Competition}){
 const rows=competition.standings||[];
 if(!rows.length)return <div className="note">Clasificación pendiente de datos verificados. <a href={competition.id==='afj'?'https://www.eafcstats.es/competitions/259':competition.id==='vpg'?'https://virtualprogaming.com/league/quinta-division-c':'https://virtualprogaming.com/league/superliga-zero-spain'} target="_blank" rel="noreferrer">Ver fuente oficial ↗</a></div>;
 return <><div className="tablewrap"><table className="standings"><thead><tr><th>POS</th><th>EQUIPO</th><th>PJ</th><th>G</th><th>E</th><th>P</th><th>DG</th><th>PTS</th></tr></thead><tbody>{rows.map((r,i)=><tr key={i} className={/los\\s*intocables/i.test(r.team||'')?'club-row':''}><td>{r.position??i+1}</td><td className="team-name">{r.team||'—'}</td><td>{r.played??'—'}</td><td>{r.won??'—'}</td><td>{r.drawn??'—'}</td><td>{r.lost??'—'}</td><td>{r.gd??'—'}</td><td><strong>{r.points??'—'}</strong></td></tr>)}</tbody></table></div><p className="standings-caption">Datos de la última instantánea disponible · {competition.updated_at?.slice(0,10)||'Fecha no disponible'}</p></>;
}
const titles:Record<Page,string>={media:'Media Hub',season:'Season Reveal',broadcast:'Broadcast Studio',videos:'Vídeos y clips',inicio:'Inicio',competiciones:'Competiciones',partidos:'Partidos',plantilla:'Plantilla',clasificaciones:'Clasificaciones',alineacion:'Alineación'};
const style=`
/* Vista compacta de partidos, diseñada para móvil */
.match-center{width:100%;min-width:0}.match-filters{display:flex;gap:6px;overflow-x:auto;padding:2px 0 13px;margin-bottom:10px;scrollbar-width:none}.match-filters button{flex:0 0 auto;background:#1c1d24;border:1px solid #ffffff22;border-radius:6px;color:#ddd;padding:8px 11px;font-size:12px;font-weight:700}.match-filters button.chosen{background:#be243f;color:white}.match-entry{background:#17181e;border:1px solid #ffffff1c;border-radius:9px;margin:9px 0;overflow:hidden}.match-main{width:100%;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:13px 14px;background:transparent;color:white;border:0;text-align:left}.match-ident{min-width:0;flex:1}.match-ident h3{font:800 18px 'Barlow Condensed',sans-serif;line-height:1.12;margin:5px 0;overflow-wrap:anywhere}.match-ident h3 span{color:#e6445d}.match-ident small{font-size:11px;color:#a7a7b2}.match-league{font-size:10px;color:#ef5068;font-weight:800}.match-result{text-align:right;flex-shrink:0}.match-result strong{display:block;font:900 25px 'Barlow Condensed',sans-serif;white-space:nowrap}.match-result small{display:block;color:#aaa;font-size:10px;margin-top:5px}.match-expanded{padding:12px 14px;border-top:1px solid #ffffff1b}.match-expanded h4{font-size:15px;color:#f05269;margin:6px 0 12px}.match-stat-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.match-stat-grid>div{display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0;background:#25262e;border-radius:5px;padding:9px}.match-stat-grid span{font-size:11px;color:#c4c4cd;overflow-wrap:anywhere}.match-stat-grid b{font-size:12px;text-align:right}.match-players section{padding:12px 0;border-top:1px solid #ffffff20}.match-players section>strong{display:block;margin-bottom:9px}.head{flex-wrap:wrap;gap:9px}.account-actions{margin-left:auto}.account-btn{padding:9px 12px}@media(max-width:600px){.header .head{display:flex;flex-direction:column;align-items:stretch;padding:12px 0;gap:10px}.header .logo{font-size:17px;justify-content:center;text-align:center}.header .menu{display:flex;flex-wrap:nowrap;overflow-x:auto;justify-content:flex-start;width:100%;gap:3px;padding-bottom:4px;scrollbar-width:none}.header .menu button{font-size:12px;white-space:nowrap;padding:9px 10px;flex:0 0 auto}.header .account-actions{width:100%;display:flex;justify-content:center;padding:0}.header .account-btn{font-size:12px;padding:9px 14px}.section{padding-top:14px}.section .title{font-size:clamp(30px,9vw,48px);margin:8px 0 15px}.match-main{padding:11px}.match-ident h3{font-size:17px}.match-result strong{font-size:23px}.match-expanded{padding:11px}.match-stat-grid>div{padding:8px 7px}}

.match-summary{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:22px}.match-summary>div{padding:20px;border:1px solid #ffffff20;background:#181920;border-radius:10px}.match-summary span{display:block;color:#b2b2bc;font-size:10px;font-weight:800;letter-spacing:1px}.match-summary strong{font:900 36px 'Barlow Condensed',sans-serif;color:#ed4258}.match-filters{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:22px}.match-filters button{background:#22232b;border:1px solid #ffffff20;border-radius:7px;color:#eee;padding:10px 13px;font-size:12px;font-weight:800}.match-filters button.chosen{background:#c82743}.match-entry{background:#17181e;border:1px solid #ffffff20;border-radius:12px;margin:12px 0;overflow:hidden}.match-main{display:flex;justify-content:space-between;gap:15px;width:100%;padding:20px;text-align:left;background:none;border:0;color:white}.match-main h3{font:800 clamp(19px,3vw,27px) 'Barlow Condensed',sans-serif;margin:10px 0}.match-main h3 span{color:#f04c65}.match-main small,.match-score small{color:#a6a6b1;font-size:11px}.match-league{color:#ed4258;font-size:10px;font-weight:900;letter-spacing:1px}.match-score{text-align:right;white-space:nowrap;font:900 30px 'Barlow Condensed',sans-serif}.match-score small{display:block;font:700 10px Inter,sans-serif;margin-top:9px}.match-expanded{padding:20px;border-top:1px solid #ffffff20}.match-expanded h4{color:#ed4258}.match-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}.match-facts>div{background:#25262f;padding:10px;border-radius:6px;min-width:0;overflow-wrap:anywhere}.match-facts span{display:block;color:#aaa;font-size:10px}.match-facts strong{font-size:13px}.match-players section{border-top:1px solid #ffffff20;margin-top:15px;padding-top:15px}@media(max-width:540px){.match-summary{grid-template-columns:1fr 1fr 1fr;gap:6px}.match-summary>div{padding:10px}.match-summary strong{font-size:26px}.match-summary span{font-size:8px}.match-main{padding:13px}.match-score{font-size:23px}}

.account-actions{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:8px}.account-btn{display:inline-flex;align-items:center;justify-content:center;background:#c82743;color:#fff;border-radius:7px;padding:11px 15px;font-size:12px;font-weight:800;white-space:nowrap}.account-btn:hover{background:#e43a56}.account-muted{background:#272832}.account-name{font-size:12px;color:#fff;font-weight:700}.head{flex-wrap:wrap}@media(max-width:850px){.account-actions{width:100%;padding-bottom:5px}}

.helper-form{display:grid;gap:9px;margin:16px 0;padding:15px;border:1px solid #ffffff25;background:#22232b;border-radius:9px}.helper-form strong{font-size:13px;letter-spacing:1px}.helper-form input{min-width:0;padding:11px;border:1px solid #ffffff30;border-radius:6px;background:#11131a;color:#fff}.helper-form button{background:#cb2945;color:white;border:0;border-radius:6px;padding:12px;font-weight:800}.helper-removal{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}.helper-removal button{font-size:11px;border:1px solid #ffffff25;color:#e5b4bd;background:transparent;padding:8px;border-radius:6px}

.kit-editor{background:linear-gradient(130deg,#20232d,#111219);border:1px solid #ffffff22;border-radius:12px;padding:19px;margin:0 0 17px}.kit-editor-heading{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center}.kit-editor-heading strong{font:800 21px 'Barlow Condensed',sans-serif;letter-spacing:1px}.kit-editor-heading span,.kit-preview span{font-size:10px;color:#aeb1bd}.kit-options{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}.kit-options label{display:flex;align-items:center;gap:8px;font-size:11px;font-weight:700;color:#e0e0e7;background:#ffffff0b;border:1px solid #ffffff15;border-radius:8px;padding:8px}.kit-options input[type=color]{width:36px;height:30px;border:0;background:transparent;cursor:pointer}.kit-options select{background:#191b23;border:1px solid #ffffff30;color:#fff;padding:8px;border-radius:6px}.kit-preview{display:flex;align-items:center;gap:10px;margin-top:12px}.kit-preview .jersey{width:65px;height:65px}.pitch-slot .jersey{width:100%;max-width:78px;height:64px;filter:drop-shadow(0 6px 5px #0009);transition:transform .18s}.pitch-slot:hover .jersey,.pitch-slot.active .jersey{transform:scale(1.12)}.pitch-slot{width:20%}.pitch-name{font-size:clamp(9px,1.2vw,12px);font-weight:900;letter-spacing:.3px}.pitch-pos{font-weight:800;color:#cfe4d8}.pitch{background:repeating-linear-gradient(0deg,#0f4035 0%,#0f4035 12.5%,#154d3e 12.5%,#154d3e 25%)}@media(max-width:500px){.pitch-slot .jersey{height:48px}.pitch-slot{width:20%}.kit-editor{padding:12px}}

.lineup-controls .lineup-export{background:#cf2944;border-color:#f35b70;color:#fff;box-shadow:0 5px 18px #0005}.lineup-controls .lineup-export:hover{background:#eb3c57}

.lineup-layout{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(250px,1fr);gap:24px;align-items:start}.lineup-controls{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px;flex-wrap:wrap}.lineup-controls label{font-size:12px;font-weight:800;color:#d7d7dd}.lineup-controls select,.lineup-controls button,.remove-slot{margin-left:10px;background:#1c1e24;border:1px solid #ffffff30;border-radius:6px;color:white;padding:11px;font-weight:700}.pitch{position:relative;aspect-ratio:3/4;background:repeating-linear-gradient(0deg,#164e3d 0%,#164e3d 12.5%,#195943 12.5%,#195943 25%);border:3px solid #c0d9c85c;border-radius:9px;overflow:hidden;max-width:640px;margin:auto}.pitch:before{content:'';position:absolute;inset:5%;border:2px solid #ffffff50;pointer-events:none}.pitch-mid{position:absolute;left:5%;right:5%;top:50%;border-top:2px solid #ffffff50}.pitch-circle{position:absolute;left:50%;top:50%;width:25%;aspect-ratio:1;border:2px solid #ffffff50;border-radius:50%;transform:translate(-50%,-50%)}.pitch-box{position:absolute;left:25%;width:50%;height:15%;border:2px solid #ffffff50}.pitch-box-top{top:5%;border-top:0}.pitch-box-bottom{bottom:5%;border-bottom:0}.pitch-slot{position:absolute;transform:translate(-50%,-50%);width:18%;min-width:52px;border:0;background:transparent;color:white;display:flex;align-items:center;flex-direction:column;gap:2px;padding:0;z-index:1;touch-action:manipulation}.pitch-shirt{display:grid;place-items:center;width:43px;height:43px;background:#cf2944;border:2px solid #ffb7c3;border-radius:13px 13px 7px 7px;box-shadow:0 3px 14px #0008;font-weight:900;font-size:15px}.pitch-slot.active .pitch-shirt{outline:3px solid #fff}.pitch-name{background:#0c1114df;border-radius:4px;padding:3px 5px;font-size:clamp(8px,1.2vw,11px);font-weight:900;max-width:100%;overflow:hidden;text-overflow:ellipsis}.pitch-pos{font-size:9px;color:#e4f0e8}.lineup-help{font-size:12px;line-height:1.7;color:#a7a7b1}.lineup-roster{background:#17181e;border:1px solid #ffffff20;border-radius:9px;padding:18px}.lineup-roster h3{display:flex;justify-content:space-between;margin:0;font:800 27px 'Barlow Condensed'}.lineup-roster h3 span{color:#e33149}.lineup-roster p{color:#9fa0ac;font-size:12px;line-height:1.6}.lineup-player-list{display:grid;gap:6px;max-height:620px;overflow:auto}.lineup-player{width:100%;background:#22232a;border:1px solid #ffffff17;border-radius:6px;padding:10px;display:flex;align-items:center;gap:12px;text-align:left;color:white}.lineup-player b{color:#ee425b;min-width:35px}.lineup-player span{font-weight:700;font-size:12px;flex:1}.lineup-player small{display:block;color:#9e9fa9;font-size:10px;margin-top:3px}.lineup-player em{font-style:normal;font-size:9px;color:#aeb0bb}.lineup-player.selected{border-color:#ff526c;background:#4c202c}.lineup-player.used{opacity:.76}.remove-slot{margin:15px 0 0;width:100%}@media(max-width:780px){.lineup-layout{grid-template-columns:1fr}.lineup-player-list{grid-template-columns:repeat(2,minmax(0,1fr));max-height:none}.pitch-name{font-size:10px}}@media(max-width:420px){.pitch-shirt{width:34px;height:34px;font-size:12px}.pitch-slot{min-width:45px}.lineup-player-list{grid-template-columns:1fr}}

@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800;900&family=Inter:wght@400;500;600;700;800&display=swap');
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#0b0c10;color:#f7f7f8;font-family:Inter,system-ui,sans-serif}button{cursor:pointer;font:inherit}a{color:inherit;text-decoration:none}.app{min-height:100vh;background:radial-gradient(ellipse at 85% 12%,#4e101a40,transparent 42%),#0b0c10}.wrap{width:min(1120px,calc(100% - 40px));margin:auto}.header{border-bottom:1px solid #ffffff15;background:#0c0d11e8;position:sticky;top:0;z-index:2;backdrop-filter:blur(12px)}.head{min-height:78px;display:flex;align-items:center;justify-content:space-between;gap:20px}.logo{display:flex;align-items:center;gap:12px;font:900 25px 'Barlow Condensed',sans-serif;letter-spacing:.5px}.shield{display:grid;place-items:center;width:42px;height:46px;background:#db2b43;color:white;clip-path:polygon(50% 0,96% 17%,96% 76%,50% 100%,4% 76%,4% 17%);font:900 17px Inter,sans-serif}.logo em{font-style:normal;color:#ec344d}.menu{display:flex;gap:6px;flex-wrap:wrap}.menu button{border:0;background:none;color:#a9a9b4;padding:10px 12px;border-radius:5px;font-size:12px;font-weight:700}.menu button:hover,.menu button.selected{color:#fff;background:#bc2238}.home{padding:105px 0 90px}.eyebrow{font-size:11px;font-weight:800;letter-spacing:3px;color:#ed4258;text-transform:uppercase}.hero-title{font:900 clamp(65px,10vw,128px)/.85 'Barlow Condensed',sans-serif;margin:24px 0 22px;text-transform:uppercase;letter-spacing:-1px}.hero-title span{color:#e33149}.subtitle{color:#a7a7b1;font-size:15px;line-height:1.7;max-width:520px;margin-bottom:48px}.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px}.tile{border:1px solid #ffffff1c;border-radius:8px;background:linear-gradient(145deg,#1b1c23,#121319);text-align:left;color:white;padding:29px;min-height:170px;transition:transform .2s,border-color .2s}.tile:hover{transform:translateY(-4px);border-color:#df3049}.tile-top{display:flex;justify-content:space-between;color:#eb3b52;font-size:12px;font-weight:800}.tile h2{font:800 37px 'Barlow Condensed',sans-serif;text-transform:uppercase;margin:20px 0 6px}.tile p{color:#a7a7b2;font-size:12px;margin:0}.section{padding:70px 0 100px;min-height:70vh}.title{font:900 clamp(46px,7vw,75px) 'Barlow Condensed',sans-serif;text-transform:uppercase;margin:12px 0 30px}.back{border:1px solid #ffffff35;background:none;color:#fff;padding:11px 15px;border-radius:5px;font-size:12px;font-weight:700}.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.card{background:#17181e;border:1px solid #ffffff18;padding:24px;border-radius:7px}.card h3{font:800 27px 'Barlow Condensed',sans-serif;margin:5px 0 16px}.card p{color:#a8a8b3;font-size:13px;line-height:1.7}.tag{font-size:10px;letter-spacing:1.5px;font-weight:800;color:#e84259}.players{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.player{display:flex;align-items:center;gap:14px;background:#17181e;border:1px solid #ffffff15;border-radius:6px;padding:17px}.num{font:900 36px 'Barlow Condensed',sans-serif;color:#e53850;min-width:43px}.player strong{font-size:13px}.player small{display:block;color:#a2a2ac;font-size:11px;margin-top:4px}.note{background:#21171d;border-left:3px solid #df3047;color:#c9bfc4;padding:19px 22px;font-size:13px;line-height:1.6}.tablewrap{overflow:auto;margin-top:16px;border:1px solid #ffffff18;border-radius:6px}table{width:100%;border-collapse:collapse;min-width:480px}td,th{text-align:left;border-bottom:1px solid #ffffff14;padding:14px;font-size:12px}th{color:#ed4258;background:#1a1b21}.x-news{position:fixed;bottom:22px;right:22px;z-index:20;display:flex;flex-direction:column;align-items:flex-end;gap:12px}.x-launch{border:1px solid #f14b61;background:#c5223b;color:white;border-radius:100px;box-shadow:0 8px 35px #0009;padding:13px 20px;display:flex;align-items:center;gap:10px;font-size:12px;font-weight:800}.x-symbol{font-size:22px;line-height:1}.x-panel{width:min(370px,calc(100vw - 30px));height:min(620px,calc(100vh - 110px));max-height:calc(100vh - 90px);display:flex;flex-direction:column;overflow:hidden;border:1px solid #ffffff30;background:#111218;border-radius:12px;box-shadow:0 20px 80px #000c}.x-panel-head{display:flex;justify-content:space-between;align-items:center;padding:16px 18px;background:#1c1d24;border-bottom:1px solid #ffffff18}.x-panel-head strong{font-size:12px;letter-spacing:1px}.x-panel-head small{display:block;margin-top:5px;color:#a4a4af;font-size:11px}.x-panel-head button{border:0;background:transparent;color:#fff;font-size:28px;line-height:1}.x-feed{overflow-y:auto;overscroll-behavior:contain;min-height:220px;flex:1;padding:8px;scrollbar-width:thin;scrollbar-color:#b82c47 #111218}.x-feed>a{display:block;text-align:center;padding:45px 10px;color:#f26b7d;font-size:13px}.x-panel-foot{padding:12px 17px;border-top:1px solid #ffffff17;text-align:right}.x-panel-foot a{font-size:12px;font-weight:700;color:#ef536a}@media(max-width:540px){.x-news{right:12px;bottom:12px}.x-panel{max-height:65vh}}.standings th:not(:nth-child(2)),.standings td:not(:nth-child(2)){text-align:center}.standings .team-name{font-weight:700;min-width:180px}.standings .club-row{background:#64202e!important;color:#fff}.standings .club-row td{border-color:#c32a4166}.standings-caption{color:#8e8e99;font-size:11px;margin-top:12px}.note a{color:#ff6b80}.footer{border-top:1px solid #ffffff16;color:#92929c;font-size:11px;padding:25px 0}.footer .wrap{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
@media(max-width:850px){.head{flex-direction:column;padding:15px 0}.menu{justify-content:center}.cards{grid-template-columns:1fr}.players{grid-template-columns:repeat(2,minmax(0,1fr))}.home{padding-top:75px}}@media(max-width:540px){.tiles{grid-template-columns:1fr}.players{grid-template-columns:1fr}.hero-title{font-size:65px}.tile{min-height:140px}.logo{font-size:22px}.menu button{padding:9px}}
`;
const formations=Object.fromEntries(formationNames.map(f=>[f,formationRows(f).map(r=>r.length)])) as Record<Formation,number[]>;
type PitchPosition={x:number;y:number;label:string};
const tacticalPositions:Partial<Record<Formation,PitchPosition[]>>={
 '4-3-3':[
 {x:21,y:17,label:'EI'},{x:50,y:13,label:'DC'},{x:79,y:17,label:'ED'},
 {x:28,y:40,label:'MC'},{x:50,y:48,label:'MCD'},{x:72,y:40,label:'MC'},
 {x:13,y:70,label:'LI'},{x:38,y:75,label:'DFC'},{x:62,y:75,label:'DFC'},{x:87,y:70,label:'LD'},
 {x:50,y:90,label:'POR'}],
 '4-4-2':[
 {x:38,y:16,label:'DC'},{x:62,y:16,label:'DC'},
 {x:13,y:43,label:'MI'},{x:39,y:47,label:'MC'},{x:61,y:47,label:'MC'},{x:87,y:43,label:'MD'},
 {x:13,y:70,label:'LI'},{x:38,y:75,label:'DFC'},{x:62,y:75,label:'DFC'},{x:87,y:70,label:'LD'},
 {x:50,y:90,label:'POR'}],
 '4-2-3-1':[
 {x:50,y:12,label:'DC'},
 {x:20,y:34,label:'MI'},{x:50,y:35,label:'MCO'},{x:80,y:34,label:'MD'},
 {x:38,y:55,label:'MCD'},{x:62,y:55,label:'MCD'},
 {x:13,y:74,label:'LI'},{x:38,y:76,label:'DFC'},{x:62,y:76,label:'DFC'},{x:87,y:74,label:'LD'},
 {x:50,y:91,label:'POR'}],
 '3-5-2':[
 {x:38,y:14,label:'DC'},{x:62,y:14,label:'DC'},
 {x:50,y:34,label:'MCO'},
 {x:13,y:49,label:'CAI'},{x:37,y:52,label:'MC'},{x:63,y:52,label:'MC'},{x:87,y:49,label:'CAD'},
 {x:26,y:75,label:'DFC'},{x:50,y:78,label:'DFC'},{x:74,y:75,label:'DFC'},
 {x:50,y:91,label:'POR'}],
 '5-3-2':[
 {x:38,y:15,label:'DC'},{x:62,y:15,label:'DC'},
 {x:28,y:44,label:'MC'},{x:50,y:48,label:'MCD'},{x:72,y:44,label:'MC'},
 {x:11,y:69,label:'CAI'},{x:30,y:75,label:'DFC'},{x:50,y:78,label:'DFC'},{x:70,y:75,label:'DFC'},{x:89,y:69,label:'CAD'},
 {x:50,y:91,label:'POR'}],
 '4-1-2-1-2':[
 {x:38,y:13,label:'DC'},{x:62,y:13,label:'DC'},
 {x:50,y:32,label:'MCO'},
 {x:27,y:48,label:'MC'},{x:73,y:48,label:'MC'},
 {x:50,y:60,label:'MCD'},
 {x:12,y:74,label:'LI'},{x:38,y:78,label:'DFC'},{x:62,y:78,label:'DFC'},{x:88,y:74,label:'LD'},
 {x:50,y:91,label:'POR'}]
};

function positions(shape:Formation):PitchPosition[]{return tacticalPositions[shape]||formationRows(shape).flatMap((row,i,rows)=>row.map((label,j)=>({x:row.length===1?50:12+j*76/(row.length-1),y:13+i*78/(rows.length-1),label})));}
type Kit={primary:string;secondary:string;trim:string;pattern:'solid'|'stripe'|'halves'};
const defaultKit:Kit={primary:'#C81F3D',secondary:'#111827',trim:'#F4F4F5',pattern:'stripe'};
const kitPath='M -23 -32 L -37 -23 L -49 -8 L -36 2 L -29 -7 L -29 34 Q 0 40 29 34 L 29 -7 L 36 2 L 49 -8 L 37 -23 L 23 -32 L 12 -37 Q 0 -27 -12 -37 Z';
function Jersey({number,kit}:{number:string;kit:Kit}){
 const id=useRef('kit'+Math.random().toString(36).slice(2)).current;
 return <svg className="jersey" viewBox="-54 -46 108 92" aria-hidden="true"><defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#ffffff" stopOpacity=".26"/><stop offset=".4" stopColor="#ffffff" stopOpacity="0"/><stop offset="1" stopColor="#000000" stopOpacity=".4"/></linearGradient><clipPath id={id+'clip'}><path d={kitPath}/></clipPath></defs><path d={kitPath} fill={kit.primary} stroke={kit.trim} strokeWidth="1.4"/><g clipPath={`url(#${id}clip)`}>{kit.pattern==='stripe'?<path d="M-10 -45H10V43H-10Z" fill={kit.secondary}/>:kit.pattern==='halves'?<path d="M0 -45H55V45H0Z" fill={kit.secondary}/>:null}<path d={kitPath} fill={`url(#${id})`}/></g><path d="M-12 -37 Q0 -27 12 -37" stroke={kit.trim} strokeWidth="5" fill="none"/><path d="M-39 -20 L-49 -8 M39 -20 L49 -8" stroke={kit.trim} strokeWidth="3"/><path d="M-27 30 Q0 35 27 30" stroke={kit.trim} strokeOpacity=".45" fill="none"/><text x="0" y="14" fill="#ffffff" stroke="#000000" strokeWidth=".6" paintOrder="stroke" textAnchor="middle" fontSize="27" fontWeight="900" fontFamily="Arial">{number}</text><path d="M19 -18l4 2v6l-4 3-4-3v-6z" fill={kit.trim}/></svg>;
}
function paintJersey(ctx:CanvasRenderingContext2D,x:number,y:number,number:string,kit:Kit,scale=1){
 ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);ctx.shadowColor='#0009';ctx.shadowBlur=15;ctx.shadowOffsetY=9;
 const p=new Path2D(kitPath);ctx.fillStyle=kit.primary;ctx.fill(p);ctx.shadowColor='transparent';
 ctx.save();ctx.clip(p);ctx.fillStyle=kit.secondary;if(kit.pattern==='stripe')ctx.fillRect(-10,-42,20,85);if(kit.pattern==='halves')ctx.fillRect(0,-42,55,85);
 const shine=ctx.createLinearGradient(-40,-40,40,40);shine.addColorStop(0,'#ffffff55');shine.addColorStop(.48,'#ffffff00');shine.addColorStop(1,'#00000066');ctx.fillStyle=shine;ctx.fill(p);ctx.restore();
 ctx.strokeStyle=kit.trim;ctx.lineWidth=2;ctx.stroke(p);ctx.beginPath();ctx.moveTo(-12,-37);ctx.quadraticCurveTo(0,-27,12,-37);ctx.stroke();
 ctx.fillStyle='#fff';ctx.strokeStyle='#10131c';ctx.lineWidth=2;ctx.textAlign='center';ctx.font='900 27px Arial';ctx.strokeText(number,0,14);ctx.fillText(number,0,14);ctx.restore();
}
async function exportLineup(formation:Formation,slots:(number|null)[],kit:Kit,share:boolean,roster:string[][]){
 const canvas=document.createElement('canvas');canvas.width=1080;canvas.height=1350;
 const ctx=canvas.getContext('2d');if(!ctx)throw new Error('No se pudo generar la imagen');
 const W=1080,H=1350;
 const bg=ctx.createLinearGradient(0,0,W,H);bg.addColorStop(0,'#12141d');bg.addColorStop(.65,'#080b10');bg.addColorStop(1,'#26101b');ctx.fillStyle=bg;ctx.fillRect(0,0,W,H);
 ctx.fillStyle=kit.primary;ctx.fillRect(0,0,W,10);
 ctx.fillStyle='#ffffff08';ctx.beginPath();ctx.arc(920,30,300,0,Math.PI*2);ctx.fill();
 ctx.textAlign='left';ctx.fillStyle='#fff';ctx.font='900 70px Arial';ctx.fillText('LOS INTOCABLES',65,103);
 ctx.fillStyle=kit.primary;ctx.fillRect(65,123,52,5);
 ctx.fillStyle='#d4d5de';ctx.font='bold 22px Arial';ctx.fillText('FC 27  /  ONCE TITULAR',65,166);
 ctx.textAlign='right';ctx.fillStyle='#ffffff';ctx.font='900 45px Arial';ctx.fillText(formation,1015,162);
 ctx.fillStyle='#a6a9b5';ctx.font='bold 16px Arial';ctx.fillText('SISTEMA TÁCTICO',1015,119);
 const px=48,py=202,pw=984,ph=1022;
 const grass=ctx.createLinearGradient(px,py,px+pw,py+ph);grass.addColorStop(0,'#173d36');grass.addColorStop(.55,'#0d302d');grass.addColorStop(1,'#092321');ctx.fillStyle=grass;ctx.fillRect(px,py,pw,ph);
 for(let i=0;i<12;i++){ctx.fillStyle=i%2===0?'#ffffff08':'#00000009';ctx.fillRect(px,py+i*ph/12,pw,ph/12)}
 const vignette=ctx.createRadialGradient(540,py+ph*.46,120,540,py+ph*.46,700);vignette.addColorStop(0,'#00000000');vignette.addColorStop(1,'#00000070');ctx.fillStyle=vignette;ctx.fillRect(px,py,pw,ph);
 ctx.strokeStyle='#ffffff34';ctx.lineWidth=2.5;ctx.strokeRect(px+25,py+25,pw-50,ph-50);
 ctx.beginPath();ctx.moveTo(px+25,py+ph/2);ctx.lineTo(px+pw-25,py+ph/2);ctx.stroke();
 ctx.beginPath();ctx.arc(540,py+ph/2,110,0,Math.PI*2);ctx.stroke();
 ctx.strokeRect(px+pw*.24,py+25,pw*.52,135);ctx.strokeRect(px+pw*.24,py+ph-160,pw*.52,135);
 const portraits=await loadPortraits(roster);
 const coords=positions(formation);
 coords.forEach((p,i)=>{
  const idx=slots[i];const player=idx===null?null:roster[idx];
  const x=px+(11+p.x*.78)/100*pw;
  const y=py+(5+p.y*.88)/100*ph;
  ctx.fillStyle='#00000048';ctx.beginPath();ctx.ellipse(x,y+28,52,14,0,0,Math.PI*2);ctx.fill();
  const im=player&&portraits[player[2]];if(im)paintPortrait(ctx,im,x,y-18,86,98);else paintJersey(ctx,x,y-13,player?player[2]:'+',kit,1.03);
  const name=player?player[0]:'POR ASIGNAR';
  ctx.font='900 19px Arial';const textWidth=Math.min(140,ctx.measureText(name).width+22);
  const labelWidth=Math.max(91,textWidth);
  ctx.fillStyle='#090d14ed';ctx.beginPath();ctx.roundRect(x-labelWidth/2,y+33,labelWidth,30,6);ctx.fill();
  ctx.fillStyle='#ffffff';ctx.textAlign='center';ctx.fillText(name,x,y+54,130);
  ctx.fillStyle='#e6f2ed';ctx.font='bold 14px Arial';ctx.fillText(p.label,x,y+81);
 });
 ctx.fillStyle='#10131b';ctx.fillRect(0,1224,W,126);
 ctx.fillStyle=kit.primary;ctx.fillRect(65,1262,7,46);
 ctx.textAlign='left';ctx.fillStyle='#fff';ctx.font='900 27px Arial';ctx.fillText('LOS INTOCABLES FC',91,1281);
 ctx.fillStyle='#9ca1af';ctx.font='bold 17px Arial';ctx.fillText('COMPETICIÓN · FC 27',91,1306);
 ctx.textAlign='right';ctx.fillStyle='#fff';ctx.font='900 23px Arial';ctx.fillText('MATCHDAY XI',1015,1284);
 ctx.fillStyle='#9ca1af';ctx.font='17px Arial';ctx.fillText('ORGULLO INTOCABLE',1015,1309);
 const blob=await new Promise<Blob>((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('Error al exportar')),'image/png'));
 const file=new File([blob],'los-intocables-once-oficial.png',{type:'image/png'});
 if(share&&navigator.share&&navigator.canShare?.({files:[file]})){
  try{await navigator.share({files:[file],title:'Once titular · Los Intocables FC 27'});return}catch(err){if((err as Error).name==='AbortError')return}
 }
 const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=file.name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function Lineup({players}:{players:string[][]}){
 const [formation,setFormation]=useState<Formation>(()=>{try{const v=localStorage.getItem('li-formation');return v&&v in formations?v as Formation:'4-3-3'}catch{return '4-3-3'}});
 const [slots,setSlots]=useState<(number|null)[]>(()=>{try{const v=JSON.parse(localStorage.getItem('li-lineup')||'[]');return Array.isArray(v)?Array.from({length:11},(_,i)=>typeof v[i]==='number'&&v[i]>=0&&v[i]<1000?v[i]:null):Array(11).fill(null)}catch{return Array(11).fill(null)}});
 const [helpers,setHelpers]=useState<string[][]>(()=>{try{const v=JSON.parse(localStorage.getItem('li-helpers')||'[]');return Array.isArray(v)?v.filter((p:unknown)=>Array.isArray(p)&&typeof p[0]==='string'&&typeof p[2]==='string'):[]}catch{return []}});
 const [helperName,setHelperName]=useState('');
 const [helperNumber,setHelperNumber]=useState('');
 const roster=[...players,...helpers];
 const addHelper=()=>{const name=helperName.trim().toUpperCase();if(!name)return;setHelpers(old=>[...old,[name,'AYUDA',helperNumber.trim()||'—']]);setHelperName('');setHelperNumber('')};
 const removeHelper=(index:number)=>{setHelpers(old=>old.filter((_,i)=>i!==index));setSlots(old=>old.map(n=>n===players.length+index?null:n!==null&&n>players.length+index?n-1:n))};
 useEffect(()=>{try{localStorage.setItem('li-helpers',JSON.stringify(helpers))}catch{}},[helpers]);
 const [selected,setSelected]=useState<number|null>(null);
 const [active,setActive]=useState<number|null>(null);
 const [exportError,setExportError]=useState('');
 const [kit,setKit]=useState<Kit>(()=>{try{const k=JSON.parse(localStorage.getItem('li-kit')||'null');return k&&/^#[0-9a-f]{6}$/i.test(k.primary)&&/^#[0-9a-f]{6}$/i.test(k.secondary)&&/^#[0-9a-f]{6}$/i.test(k.trim)&&['solid','stripe','halves'].includes(k.pattern)?k:defaultKit}catch{return defaultKit}});
 useEffect(()=>{try{localStorage.setItem('li-formation',formation);localStorage.setItem('li-lineup',JSON.stringify(slots))}catch{}},[formation,slots]);
 useEffect(()=>{try{localStorage.setItem('li-kit',JSON.stringify(kit))}catch{}},[kit]);
 const assign=(slot:number,player:number|null)=>{
  setSlots(old=>{const next=[...old];if(player!==null){const previous=next.indexOf(player);if(previous!==-1&&previous!==slot)next[previous]=next[slot];}next[slot]=player;return next});
  setActive(null);setSelected(null);
 };
 const pick=(index:number)=>{if(active!==null){assign(active,index);return}setSelected(index)};
 const drop=(slot:number,e:React.DragEvent)=>{e.preventDefault();const raw=e.dataTransfer.getData('text/plain');if(raw.startsWith('player:')){const n=Number(raw.slice(7));if(Number.isInteger(n)&&n>=0&&n<roster.length)assign(slot,n)}else if(raw.startsWith('slot:')){const from=Number(raw.slice(5));if(from>=0&&from<11){setSlots(old=>{const next=[...old];[next[from],next[slot]]=[next[slot],next[from]];return next})}}};
 const coords=positions(formation);
 return <div className="lineup-layout"><div><div className="lineup-controls"><label>FORMACIÓN <select value={formation} onChange={e=>setFormation(e.target.value as Formation)}>{Object.keys(formations).map(f=><option key={f} value={f}>{f}</option>)}</select></label><button onClick={()=>{setSlots(Array(11).fill(null));setActive(null);setSelected(null)}}>Vaciar once</button><button className="lineup-export" onClick={()=>{setExportError('');exportLineup(formation,slots,kit,false,roster).catch(()=>setExportError('No se pudo generar la imagen.'))}}>📸 Descargar imagen</button><button className="lineup-export" onClick={()=>{setExportError('');exportLineup(formation,slots,kit,true,roster).catch(()=>setExportError('No se pudo compartir la imagen.'))}}>Compartir once</button></div><div className="kit-editor"><div className="kit-editor-heading"><strong>DISEÑA TU EQUIPACIÓN</strong><span>Personaliza los colores y el estilo del once</span></div><div className="kit-options"><label>Principal <input aria-label="Color principal" type="color" value={kit.primary} onChange={e=>setKit(k=>({...k,primary:e.target.value}))}/></label><label>Secundario <input aria-label="Color secundario" type="color" value={kit.secondary} onChange={e=>setKit(k=>({...k,secondary:e.target.value}))}/></label><label>Detalles <input aria-label="Color de detalles" type="color" value={kit.trim} onChange={e=>setKit(k=>({...k,trim:e.target.value}))}/></label><label>Diseño <select value={kit.pattern} onChange={e=>setKit(k=>({...k,pattern:e.target.value as Kit['pattern']}))}><option value="stripe">Franja central</option><option value="halves">Mitades</option><option value="solid">Liso</option></select></label></div><div className="kit-preview"><Jersey number="10" kit={kit}/><span>VISTA PREVIA · EQUIPACIÓN TITULAR</span></div></div><div className="pitch" aria-label="Campo de fútbol para organizar la alineación"><div className="pitch-mid"/><div className="pitch-circle"/><div className="pitch-box pitch-box-top"/><div className="pitch-box pitch-box-bottom"/>{coords.map((p,i)=>{const n=slots[i];const player=n===null?null:roster[n];return <button key={i} className={'pitch-slot'+(active===i?' active':'')} style={{left:p.x+'%',top:p.y+'%'}} draggable={n!==null} onDragStart={e=>e.dataTransfer.setData('text/plain','slot:'+i)} onDragOver={e=>e.preventDefault()} onDrop={e=>drop(i,e)} onClick={()=>{if(selected!==null)assign(i,selected);else setActive(active===i?null:i)}} title="Pulsa para elegir un jugador o arrastra uno aquí">{portraitUrl(player)?<img src={portraitUrl(player)} alt={player?.[0]} style={{width:48,height:58,objectFit:'cover',objectPosition:'top',borderRadius:7}}/>:<Jersey number={player?player[2]:'+'} kit={kit}/>}<span className="pitch-name">{player?player[0]:'Elegir'}</span><span className="pitch-pos">{p.label}</span></button>})}</div>{exportError&&<p role="alert" className="lineup-help">{exportError}</p>}<p className="lineup-help">Pulsa una posición y después un jugador, o arrastra jugadores al campo. Puedes intercambiar jugadores entre posiciones. El once se guarda en este navegador.</p></div><aside className="lineup-roster"><h3>PLANTILLA <span>{slots.filter(x=>x!==null).length}/11</span></h3><p>Selecciona un jugador y toca su posición en el campo.</p><form className="helper-form" onSubmit={e=>{e.preventDefault();addHelper()}}><strong>+ AÑADIR AYUDAS</strong><input aria-label="Nombre de la ayuda" value={helperName} onChange={e=>setHelperName(e.target.value)} placeholder="Nombre del jugador" maxLength={22} required/><input aria-label="Dorsal de la ayuda" value={helperNumber} onChange={e=>setHelperNumber(e.target.value.replace(/[^0-9]/g,'').slice(0,3))} placeholder="Dorsal (opcional)" inputMode="numeric"/><button type="submit">Añadir ayuda</button></form><div className="lineup-player-list">{roster.map(([name,pos,num],i)=><button key={i} draggable onDragStart={e=>e.dataTransfer.setData('text/plain','player:'+i)} className={'lineup-player'+(selected===i?' selected':'')+(slots.includes(i)?' used':'')} onClick={()=>pick(i)}>{portraitUrl([name,pos,num])&&<img src={portraitUrl([name,pos,num])} alt="" style={{width:36,height:42,objectFit:'cover',objectPosition:'top',borderRadius:5}}/>}<b>#{num}</b><span>{name}<small>{pos}</small></span><em>{slots.includes(i)?'EN EL 11':'+'}</em></button>)}</div><div className="helper-removal">{helpers.map((p,i)=><button key={i} type="button" onClick={()=>removeHelper(i)}>Eliminar ayuda: {p[0]} ×</button>)}</div>{active!==null&&<button className="remove-slot" onClick={()=>assign(active,null)}>Quitar jugador de la posición</button>}</aside></div>;
}
function XNews(){
 const [open,setOpen]=useState(false);
 const host=useRef<HTMLDivElement>(null);
 useEffect(()=>{
  if(!open||!host.current)return;
  const target=host.current;
  target.innerHTML='';
  const posts=[
   {url:'https://x.com/AFJSpain/status/2120902736908619840',label:'Publicación de @AFJSpain'},
   {url:'https://x.com/LosIntocablesFC/status/2119166154002530365',label:'Publicación de @LosIntocablesFC'}
  ];
  for(const post of posts){
   const quote=document.createElement('blockquote');
   quote.className='twitter-tweet';
   quote.setAttribute('data-theme','dark');
   const link=document.createElement('a');
   link.href=post.url;
   link.textContent=post.label;
   link.target='_blank';
   link.rel='noopener noreferrer';
   quote.appendChild(link);
   target.appendChild(quote);
  }
  const w=window as Window & {twttr?:{widgets?:{load:(element?:HTMLElement)=>void}}};
  if(w.twttr?.widgets){w.twttr.widgets.load(target);return}
  const existing=document.querySelector<HTMLScriptElement>('script[data-x-widget="true"]');
  if(existing){existing.addEventListener('load',()=>w.twttr?.widgets?.load(target),{once:true});return}
  const script=document.createElement('script');
  script.src='https://platform.twitter.com/widgets.js';
  script.async=true;
  script.setAttribute('data-x-widget','true');
  script.onload=()=>w.twttr?.widgets?.load(target);
  document.body.appendChild(script);
 },[open]);
 return <aside className="x-news">
  {open&&<div className="x-panel" role="dialog" aria-label="Noticias de Los Intocables en X">
   <div className="x-panel-head"><div><strong>ÚLTIMAS NOTICIAS</strong><small>Los Intocables · AFJ Spain · X</small></div><button type="button" aria-label="Cerrar noticias" onClick={()=>setOpen(false)}>×</button></div>
   <div className="x-feed" ref={host}><a href="https://x.com/LosIntocablesFC/status/2119166154002530365" target="_blank" rel="noreferrer">Ver publicaciones en X</a></div>
   <div className="x-panel-foot"><a href="https://x.com/AFJSpain/status/2120902736908619840" target="_blank" rel="noreferrer">Ver último tuit en X ↗</a></div>
  </div>}
  <button type="button" className="x-launch" aria-expanded={open} onClick={()=>setOpen(v=>!v)}><span className="x-symbol">𝕏</span><span>{open?'Cerrar noticias':'Noticias del club'}</span></button>
 </aside>;
}

type MatchRecord={id:string;played_at:string;opponent:string;home_goals:number|null;away_goals:number|null;league:string|null;details:Record<string,unknown>};
const leagueLabels:Record<string,string>={all:'Todos',unassigned:'Sin clasificar',vpg:'VPG 5ª',afj:'AFJ 4ª',bronze:'Bronze Zero',friendly:'Amistosos'};
type StatDef={label:string;keys:string[];percent?:boolean};
const matchStats:StatDef[]=[
 {label:'Posesión',keys:['possession','possessionPct'],percent:true},
 {label:'Tiros',keys:['shots','shotsTotal','shotAttempts']},
 {label:'Tiros a puerta',keys:['shotsOnTarget','shotsOnGoal']},
 {label:'Pases',keys:['passesMade','passAttempts','passes']},
 {label:'Pases acertados',keys:['passesCompleted','successfulPasses']},
 {label:'Faltas',keys:['fouls','foulsCommitted']},
 {label:'Córners',keys:['corners','cornerKicks']},
 {label:'Fueras de juego',keys:['offsides','offsideCount']},
 {label:'Tarjetas amarillas',keys:['yellowCards']},
 {label:'Tarjetas rojas',keys:['redCards']}
];
const playerStats:StatDef[]=[
 {label:'Goles',keys:['goals','goalsScored']},
 {label:'Asistencias',keys:['assists']},
 {label:'Tiros',keys:['shots','shotAttempts']},
 {label:'Tiros a puerta',keys:['shotsOnTarget','shotsOnGoal']},
 {label:'Pases acertados',keys:['passesCompleted','successfulPasses']},
 {label:'Pases intentados',keys:['passesMade','passAttempts','passes']},
 {label:'Entradas ganadas',keys:['tacklesWon','tackles']},
 {label:'Intercepciones',keys:['interceptions']},
 {label:'Paradas',keys:['saves']},
 {label:'Faltas',keys:['fouls','foulsCommitted']},
 {label:'Tarjetas amarillas',keys:['yellowCards']},
 {label:'Tarjetas rojas',keys:['redCards']}
];
function pickStats(data:Record<string,unknown>,definitions:StatDef[]){
 return definitions.flatMap(({label,keys,percent})=>{
  const key=keys.find(k=>data[k]!==null&&data[k]!==undefined&&data[k]!==''&&typeof data[k]!=='object');
  if(!key)return [];
  const value=String(data[key]);
  return [{label,value:percent&&!value.includes('%')?value+'%':value}];
 });
}

function MatchLineup({players}:{players:Record<string,unknown>[]}){
 const own=players.filter(p=>String(p.clubId||p.club_id||'')==='5360'||String(p.clubName||p.teamName||'').toLowerCase().includes('intocables'));
 const roster=own.length?own:players.filter(p=>!p.clubId&&!p.clubName&&!p.teamName);
 const name=(p:Record<string,unknown>)=>String(p.playerName||p.playername||p.name||p.playerId||'Jugador');
 const pos=(p:Record<string,unknown>)=>{const v=String(p.position||p.pos||p.positionName||p.playerPosition||p.proPos||'').toLowerCase();if(['gk','goalkeeper','por','1'].includes(v))return 'POR';if(['cb','lb','rb','lwb','rwb','dfc','li','ld','2','3','4','5'].includes(v)||/defen|back|central/.test(v))return 'DEF';if(['cdm','cm','cam','lm','rm','mc','mco','mcd','6','7','8'].includes(v)||/midfield|medio/.test(v))return 'MED';if(['st','cf','lw','rw','lf','rf','dc','ei','ed','9','10','11'].includes(v)||/forward|striker|winger|delanter/.test(v))return 'DEL';return ''};
 const unique=roster.filter((p,i)=>roster.findIndex(q=>name(q)===name(p))===i);
 if(!unique.length)return <p className="lineup-unavailable">La API no ha devuelto jugadores de Los Intocables para este partido.</p>;
 return <div className="match-lineup"><div className="lineup-title"><strong>LOS INTOCABLES</strong><span>ALINEACIÓN DEL PARTIDO</span></div><div className="match-field">{['DEL','MED','DEF','POR'].map((line,i)=><div className="match-field-row" key={line} style={{top:(10+i*25)+'%'}}>{unique.filter(p=>pos(p)===line).map((p,j)=><div className="match-field-player" key={j}><div className={'match-shirt'+(line==='POR'?' keeper':'')}><span>{String(p.jerseyNumber||p.number||'')}</span></div><strong>{name(p)}</strong><small>{line}</small></div>)}</div>)}</div>{unique.some(p=>!pos(p))&&<div className="match-bench"><strong>Sin posición confirmada</strong><div>{unique.filter(p=>!pos(p)).map((p,i)=><span key={i}>{name(p)}</span>)}</div></div>}</div>;
}
function MatchCenter(){
 const [matches,setMatches]=useState<MatchRecord[]>([]);
 const [filter,setFilter]=useState('all');
 const [opened,setOpened]=useState<string|null>(null);
 const [matchTab,setMatchTab]=useState<'stats'|'lineup'>('stats');
 const [error,setError]=useState('');
 const [busy,setBusy]=useState(true);
 useEffect(()=>{fetch('/api/matches/detailed').then(r=>{if(!r.ok)throw Error('No disponible');return r.json()}).then(d=>setMatches(Array.isArray(d.matches)?d.matches:[])).catch(()=>setError('No se han podido cargar los partidos.')).finally(()=>setBusy(false))},[]);
 const shown=matches.filter(m=>filter==='all'||(filter==='unassigned'?!m.league:m.league===filter));

 return <div className="match-center"><div className="match-filters">{Object.entries(leagueLabels).map(([key,label])=><button key={key} className={filter===key?'chosen':''} onClick={()=>setFilter(key)}>{label}</button>)}</div>{busy&&<p>Cargando partidos…</p>}{error&&<p role="alert">{error}</p>}{!busy&&!error&&!shown.length&&<div className="note">No hay partidos registrados en esta categoría.</div>}{shown.map(m=>{const d=m.details||{};const players=Array.isArray(d.players)?d.players as Record<string,unknown>[]:[];const expanded=opened===m.id;const facts=pickStats(d,matchStats);return <article className="match-entry" key={m.id}><button className="match-main" onClick={()=>{setOpened(expanded?null:m.id);setMatchTab('stats')}} aria-expanded={expanded}><div className="match-ident"><span className="match-league">{leagueLabels[m.league||'unassigned']||'Sin clasificar'}</span><h3>Los Intocables <span>–</span> {m.opponent}</h3><small>{m.played_at?new Date(m.played_at).toLocaleString('es-ES',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'}):'Sin fecha'}</small></div><div className="match-result"><strong>{m.home_goals??'–'} : {m.away_goals??'–'}</strong><small>{expanded?'Cerrar −':'Estadísticas +'}</small></div></button>{expanded&&<div className="match-expanded"><div className="match-tabs"><button className={matchTab==='stats'?'active':''} onClick={()=>setMatchTab('stats')}>Estadísticas</button><button className={matchTab==='lineup'?'active':''} onClick={()=>setMatchTab('lineup')}>Alineación</button></div>{matchTab==='lineup'?<MatchLineup players={players}/>:<><h4>Estadísticas del partido</h4>{facts.length?<div className="match-stat-grid">{facts.map(({label,value})=><div key={label}><span>{label}</span><b>{value}</b></div>)}</div>:<p>No hay estadísticas generales disponibles para este partido.</p>}{players.length>0&&<><h4>Jugadores ({players.length})</h4><div className="match-players">{players.map((p,i)=><details className="player-stat-details" key={i}><summary><strong>{String(p.playername||p.playerName||p.name||'Jugador '+(i+1))}</strong><span>Ver estadísticas <span aria-hidden="true">⌄</span></span></summary><div className="match-stat-grid">{pickStats(p,playerStats).map(({label,value})=><div key={label}><span>{label}</span><b>{value}</b></div>)}</div></details>)}</div></>}</>}</div>}</article>})}</div>;
}
const eliteStyle="\n/* Cabecera minimalista: navegación desde las tarjetas de Inicio */\n.header .head{display:flex!important;flex-wrap:nowrap!important;align-items:center!important;justify-content:space-between!important;gap:12px!important;min-height:58px!important}.header .logo{min-width:0!important}.header .account-actions{width:auto!important;margin-left:auto!important;flex:0 0 auto!important}.header .menu{display:none!important}@media(max-width:600px){.header .head{display:flex!important;flex-direction:row!important;padding:10px 0!important;gap:8px!important}.header .logo{font-size:clamp(10px,2.8vw,14px)!important;white-space:nowrap!important}.header .account-actions{width:auto!important;padding:0!important}.header .account-btn{padding:8px 9px!important;font-size:10px!important}}\n"+".player-stat-details{border:1px solid #ffffff1a;border-radius:7px;background:#19171e;margin:7px 0;overflow:hidden}.player-stat-details summary{display:flex;align-items:center;justify-content:space-between;gap:12px;cursor:pointer;padding:12px 13px;list-style:none;min-height:44px}.player-stat-details summary::-webkit-details-marker{display:none}.player-stat-details summary strong{font-size:13px;color:#f5f2f5}.player-stat-details summary>span{font-size:11px;color:#c5b8c1;white-space:nowrap}.player-stat-details[open] summary{border-bottom:1px solid #ffffff1b}.player-stat-details[open] summary>span span{display:inline-block;transform:rotate(180deg)}.player-stat-details>.match-stat-grid{padding:10px}"+".match-tabs{display:flex;gap:7px;margin-bottom:14px}.match-tabs button{background:#25222a;color:#ccc;border:0;border-radius:6px;padding:9px 13px;font-weight:800;font-size:12px}.match-tabs button.active{background:#9c2038;color:#fff}.match-lineup{max-width:650px;margin:auto}.lineup-title{text-align:center;padding:10px}.lineup-title strong{display:block;font-size:21px}.lineup-title span{font-size:10px;letter-spacing:.15em;color:#bbb}.match-field{position:relative;aspect-ratio:4/5;max-height:650px;overflow:hidden;border:2px solid #ffffff50;border-radius:9px;background:repeating-linear-gradient(0deg,#0e6071 0 17%,#0a5263 17% 34%)}.match-field:before{content:'';position:absolute;inset:5%;border:2px solid #ffffff38}.match-field:after{content:'';position:absolute;top:50%;left:50%;width:28%;aspect-ratio:1;border:2px solid #ffffff38;border-radius:50%;transform:translate(-50%,-50%)}.match-field-row{position:absolute;left:2%;width:96%;display:flex;justify-content:space-around;gap:3px;z-index:2}.match-field-player{flex:1;min-width:0;max-width:110px;display:flex;flex-direction:column;align-items:center;text-align:center}.match-shirt{width:clamp(27px,8vw,53px);height:clamp(31px,9vw,59px);display:grid;place-items:center;background:linear-gradient(135deg,#ed3248,#951126);clip-path:polygon(16% 0,34% 0,40% 7%,60% 7%,66% 0,84% 0,100% 17%,88% 35%,83% 26%,83% 100%,17% 100%,17% 26%,12% 35%,0 17%)}.match-shirt.keeper{background:linear-gradient(135deg,#46464d,#17171b)}.match-shirt span{font-size:12px;font-weight:900}.match-field-player strong{font-size:clamp(9px,2.5vw,14px);overflow-wrap:anywhere;text-shadow:0 2px 4px #000}.match-field-player small{font-size:9px}.match-bench{padding:13px 0;font-size:12px}.match-bench div{display:flex;flex-wrap:wrap;gap:7px;margin-top:7px}.match-bench span{background:#28252d;border-radius:5px;padding:6px}.lineup-unavailable{color:#aaa;font-size:12px}"+"\n/* ELITE CLUB mobile refinement */\n@media(max-width:700px){\n .header .head{grid-template-columns:minmax(0,1fr) auto!important;padding-top:7px!important;padding-bottom:4px!important;gap:5px!important}\n .header .logo{font-size:clamp(10px,3.1vw,14px)!important;letter-spacing:0!important;gap:5px!important}\n .header .logo .shield{width:26px!important;height:26px!important;flex-basis:26px!important;font-size:11px!important}\n .header .logo em{font-size:9px!important}\n .header .menu{margin:0!important;padding:0 0 4px!important}\n .header .menu button{font-size:10px!important;padding:7px 9px!important}\n .header .account-btn{font-size:10px!important;padding:6px 8px!important}\n .home{padding-top:30px!important;padding-bottom:44px!important;min-height:0!important}\n .home .eyebrow{font-size:9px!important;letter-spacing:.12em!important}\n .hero-title{font-size:clamp(42px,10.4vw,69px)!important;line-height:.93!important;letter-spacing:-.045em!important;margin:13px 0 15px!important;max-width:100%!important;overflow-wrap:anywhere!important}\n .hero-title span{display:block!important;max-width:100%!important}\n .subtitle{font-size:12px!important;line-height:1.5!important;margin-bottom:21px!important;max-width:340px!important}\n .tiles{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:8px!important}\n .tile{min-height:112px!important;padding:12px!important}\n .tile h2{font-size:clamp(16px,4.6vw,22px)!important;line-height:1!important;overflow-wrap:anywhere!important;margin-bottom:5px!important}\n .tile p{font-size:10px!important;line-height:1.35!important;margin:0!important}\n .tile-top{font-size:14px!important}\n .x-launch{transform:scale(.82)!important;transform-origin:bottom right!important;right:9px!important;bottom:15px!important}\n}\n@media(max-width:380px){.hero-title{font-size:10vw!important}.logo em{display:none!important}}\n"+"\n/* ELITE CLUB · identidad premium, móvil primero */\n:root{color-scheme:dark;--elite-bg:#09090c;--elite-panel:#111116;--elite-line:#29262c;--elite-red:#a61b34;--elite-red-light:#e04861;--elite-muted:#a5a0a9}\nhtml{scroll-behavior:smooth}body{background:var(--elite-bg)!important;color:#f5f3f5!important}button,a{-webkit-tap-highlight-color:transparent}button{cursor:pointer}button:focus-visible,a:focus-visible{outline:2px solid #f06c81;outline-offset:3px}\n.app{background:radial-gradient(ellipse 70% 22% at 85% 0%,#54101c35,transparent 70%),#09090c!important;min-height:100vh}\n.wrap{max-width:1180px!important;padding-left:clamp(18px,4vw,36px)!important;padding-right:clamp(18px,4vw,36px)!important;margin-inline:auto}\n.header{position:sticky;top:0;z-index:60;background:#0b0b0ef2!important;border-bottom:1px solid #ffffff15!important;backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px)}\n.header .head{min-height:76px;gap:14px;display:flex;align-items:center;justify-content:space-between}\n.logo{display:flex!important;align-items:center;gap:10px;font-size:17px!important;letter-spacing:.045em!important;font-weight:900!important;color:#f7f4f5!important;white-space:nowrap}.logo em{font-size:10px!important;color:#db5268!important;font-style:normal}.shield{display:grid;place-items:center;flex:0 0 38px;width:38px;height:38px;background:linear-gradient(145deg,#9f172d,#4a0b16)!important;border:1px solid #db465c80!important;border-radius:9px!important;font-size:15px!important;box-shadow:0 5px 20px #ad1a3425}\n.header .menu{display:flex;align-items:center;gap:3px}.header .menu button{border:0!important;border-radius:6px!important;padding:11px 12px!important;background:transparent!important;color:#a9a4ac!important;font-size:12px!important;font-weight:700!important;white-space:nowrap;transition:color .2s,background .2s}.header .menu button:hover{color:#fff!important;background:#ffffff0b!important}.header .menu button.selected{color:#fff!important;background:#8b192d45!important;box-shadow:inset 0 -2px #b72d45}\n.account-actions{display:flex;align-items:center;gap:7px;margin:0!important;width:auto!important}.account-btn{border:1px solid #9f2940!important;border-radius:6px!important;background:#981c33!important;color:white!important;padding:10px 13px!important;font-size:11px!important;font-weight:800!important;white-space:nowrap}.account-muted{background:transparent!important;border-color:#343038!important}.account-name{color:#cfcbd0;font-size:11px}\n.home{padding-top:clamp(48px,8vw,100px)!important;padding-bottom:100px!important;min-height:75vh}.eyebrow{color:#e15b70!important;letter-spacing:.21em!important;font-size:11px!important;font-weight:800!important;text-transform:uppercase}.hero-title{font-family:'Barlow Condensed',Impact,sans-serif!important;font-size:clamp(58px,10vw,145px)!important;line-height:.87!important;letter-spacing:-.035em!important;font-weight:900!important;max-width:100%;overflow-wrap:normal;margin:24px 0!important;text-transform:uppercase;text-shadow:none!important}.hero-title span{display:block!important;color:#f5f1f2!important;-webkit-text-stroke:0!important}.subtitle{max-width:550px!important;color:#aba6ae!important;font-size:clamp(14px,1.7vw,17px)!important;line-height:1.65!important;margin-bottom:36px!important}\n.tiles{display:grid!important;grid-template-columns:repeat(3,minmax(0,1fr))!important;gap:12px!important}.tile{min-width:0;min-height:190px!important;position:relative;display:flex;flex-direction:column;align-items:flex-start;text-align:left;background:linear-gradient(145deg,#17161c,#101015)!important;border:1px solid #ffffff14!important;border-radius:10px!important;padding:24px!important;box-shadow:none!important;transition:transform .2s,border-color .2s,background .2s!important}.tile:hover{transform:translateY(-3px)!important;border-color:#a82b43!important;background:#1b171e!important}.tile:before{content:'';position:absolute;top:0;left:24px;width:36px;height:2px;background:#bd3149}.tile h2{font-family:'Barlow Condensed',sans-serif!important;font-size:27px!important;line-height:1!important;margin-top:auto!important;margin-bottom:8px!important;color:#fff!important}.tile p{font-size:12px!important;color:#99939e!important;line-height:1.5!important}.tile-top{align-self:flex-end;color:#c84359!important;font-size:18px}\n.section{padding-top:35px!important;padding-bottom:90px!important;min-height:70vh}.section .title{font-family:'Barlow Condensed',Impact,sans-serif!important;font-size:clamp(45px,7vw,82px)!important;line-height:1!important;letter-spacing:-.025em!important;margin:10px 0 32px!important}.back{font-size:12px!important;color:#c8bfc8!important;background:transparent!important;border:0!important}.cards{display:grid!important;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr))!important;gap:14px!important}.card,.player,.note{background:#141318!important;border:1px solid #ffffff17!important;border-radius:9px!important;box-shadow:none!important}.card{padding:24px!important}.card h3{font-family:'Barlow Condensed',sans-serif!important;color:#fff!important}.card p,.note{color:#b5b0b8!important}.tag{color:#d84c63!important}.players{display:grid!important;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr))!important;gap:10px!important}.player{min-height:78px!important;padding:15px!important}.player .num{color:#d64b62!important}.tablewrap{border:1px solid #ffffff1a;border-radius:9px;overflow-x:auto;background:#131217}.standings{min-width:600px}.standings th{background:#1c1820!important;color:#a9a3ad!important}.standings td{border-color:#ffffff10!important}.club-row{background:#7c172d33!important}.footer{background:#0b0b0e!important;border-top:1px solid #ffffff18!important;color:#b9b1bb!important}\n.match-entry{background:#121116!important;border:1px solid #ffffff18!important;border-radius:9px!important}.match-main{background:transparent!important}.match-league{color:#d94961!important}.match-ident h3{font-size:18px!important}.match-result strong{font-size:25px!important}.match-filters{display:flex!important;flex-wrap:nowrap!important;overflow-x:auto!important;gap:7px!important;margin:0 0 17px!important;scrollbar-width:none}.match-filters button{border-radius:6px!important;background:#1c1a21!important;color:#bdb7c0!important;padding:9px 12px!important;white-space:nowrap}.match-filters button.chosen{background:#8f1a31!important;color:white!important}.match-expanded{background:#151319!important}.match-stat-grid>div{background:#211e26!important}.match-expanded h4{color:#e25b70!important}\n.lineup-layout,.lineup-roster,.kit-editor{max-width:100%}.lineup-roster,.kit-editor{background:#151319!important;border-color:#ffffff1c!important}.lineup-controls button,.helper-form button{border-radius:6px!important}.pitch{max-width:100%}\n@media(max-width:1060px){.header .head{flex-wrap:wrap;justify-content:space-between}.header .menu{order:3;flex:1 0 100%;width:100%;overflow-x:auto;scrollbar-width:none;padding-bottom:7px}.header .menu button{flex:0 0 auto}.account-actions{order:2}.logo{order:1}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))!important}}\n@media(max-width:600px){.header .head{display:grid!important;grid-template-columns:minmax(0,1fr) auto;align-items:center!important;gap:8px!important;min-height:0;padding-top:10px!important;padding-bottom:6px!important}.header .logo{grid-column:1;grid-row:1;justify-content:flex-start!important;font-size:13px!important;gap:6px!important;min-width:0}.shield{width:30px;height:30px;flex-basis:30px;font-size:12px}.logo em{font-size:9px!important}.header .account-actions{grid-column:2;grid-row:1;justify-content:flex-end!important;gap:4px}.account-name{display:none}.account-btn{padding:7px 8px!important;font-size:10px!important}.header .menu{grid-column:1/-1;grid-row:2;order:unset!important;width:100%!important;overflow-x:auto!important;flex-wrap:nowrap!important;padding:2px 0 6px!important}.header .menu button{padding:9px 10px!important;font-size:11px!important}.home{padding-top:46px!important;padding-bottom:65px!important}.hero-title{font-size:clamp(53px,13.5vw,78px)!important;letter-spacing:-.045em!important;margin:18px 0!important}.subtitle{font-size:13px!important;max-width:330px;margin-bottom:27px!important}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:9px!important}.tile{padding:15px!important;min-height:144px!important}.tile:before{left:15px}.tile h2{font-size:21px!important}.tile p{font-size:10px!important}.section{padding-top:22px!important}.section .title{font-size:clamp(39px,11vw,54px)!important;margin:8px 0 20px!important}.section .eyebrow{font-size:9px!important}.cards{grid-template-columns:1fr!important}.card{padding:18px!important}.players{grid-template-columns:repeat(2,minmax(0,1fr))!important}.player{padding:11px!important}.match-main{padding:12px!important}.match-ident h3{font-size:16px!important}.match-result strong{font-size:22px!important}.match-stat-grid{grid-template-columns:repeat(2,minmax(0,1fr))!important}.footer .wrap{display:flex;flex-direction:column;gap:8px}}\n@media(max-width:370px){.hero-title{font-size:12.5vw!important}.tiles{grid-template-columns:1fr!important}.tile{min-height:110px!important}}\n@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}\n";

const legendaryStyle=`
:root{--legend-red:#ee2446;--legend-ink:#07070a}
body{background:#07070a!important}
.app{background:radial-gradient(ellipse 70% 32% at 78% 9%,#79132825,transparent 75%),#07070a!important;min-height:100vh}
.header{background:#09090de8!important;backdrop-filter:blur(22px);border-bottom:1px solid #ffffff17!important;position:sticky;top:0;z-index:50}
.header .head{max-width:1280px!important}
.logo{font-weight:950!important;letter-spacing:-.035em!important}
.shield{background:linear-gradient(135deg,#ff3456,#7e0923)!important;box-shadow:0 0 28px #f12b4b40;clip-path:polygon(50% 0,95% 18%,95% 75%,50% 100%,5% 75%,5% 18%);border-radius:0!important}
.account-btn{background:linear-gradient(135deg,#ec2546,#9b102e)!important;border:1px solid #ff819144!important;box-shadow:0 7px 25px #d51d3e24}
.home{position:relative;isolation:isolate;padding-top:88px!important;max-width:1280px!important;min-height:calc(100vh - 140px)}
.home:before{content:'LI';position:absolute;right:-3%;top:2%;font-size:clamp(270px,49vw,740px);font-weight:1000;letter-spacing:-.19em;line-height:.8;color:#ffffff04;z-index:-1;pointer-events:none;transform:skewX(-9deg)}
.home:after{content:'';position:absolute;right:0;top:2%;width:45%;height:70%;background:radial-gradient(ellipse,#d91b3c24,transparent 70%);filter:blur(35px);pointer-events:none;z-index:-1}
.home .eyebrow{display:inline-flex;align-items:center;border:1px solid #ff34564f;background:#ed244513;padding:10px 14px;border-radius:99px;color:#ff5b73!important;letter-spacing:.19em;font-weight:900;font-size:10px}
.hero-title{font-family:'Barlow Condensed',Impact,sans-serif!important;font-size:clamp(84px,15.2vw,215px)!important;line-height:.76!important;letter-spacing:-.045em!important;margin:45px 0 36px!important;font-weight:1000!important;text-transform:uppercase;max-width:1100px}
.hero-title span{display:block;color:#f52b4d!important;text-shadow:0 12px 75px #eb1f4640}
.subtitle{font-size:clamp(14px,1.6vw,19px)!important;line-height:1.65!important;color:#b8b6c1!important;max-width:570px!important}
.legend-hero-actions{display:flex;flex-wrap:wrap;gap:10px;margin:25px 0 48px}
.legend-hero-actions button{border:1px solid #ffffff24;background:#17141a;color:white;padding:14px 22px;border-radius:7px;font-size:12px;font-weight:900;letter-spacing:.06em;cursor:pointer;transition:transform .2s,background .2s}
.legend-hero-actions button:first-child{background:#e92447;border-color:#ff6077;box-shadow:0 10px 30px #ed244535}
.legend-hero-actions button:hover{transform:translateY(-3px);background:#aa1a36}
.legend-divider{display:flex;align-items:center;gap:18px;margin:8px 0 18px;color:#a9a2ad;font-size:10px;font-weight:900;letter-spacing:.23em}
.legend-divider:after{content:'';height:1px;background:linear-gradient(90deg,#d42747,#ffffff12);flex:1}
.tiles{gap:12px!important}
.tile{position:relative;overflow:hidden;min-height:210px!important;background:linear-gradient(145deg,#1d171e,#100f14)!important;border:1px solid #ffffff1d!important;border-radius:12px!important;padding:24px!important;transition:transform .25s,border-color .25s,box-shadow .25s!important}
.tile:after{content:'';position:absolute;width:170px;height:170px;right:-100px;bottom:-100px;border:35px solid #ed24450d;transform:rotate(30deg)}
.tile:hover{transform:translateY(-7px)!important;border-color:#e52b4e8a!important;box-shadow:0 22px 60px #0009,0 0 30px #df20401a}
.tile h2{font-size:clamp(25px,3vw,40px)!important;letter-spacing:-.02em}
.tile p{color:#aaa6b0!important;line-height:1.5}
.tile-top{color:#fa4664!important}
.section{max-width:1280px!important}
.section .title{font-family:'Barlow Condensed',Impact,sans-serif!important;font-size:clamp(50px,8vw,105px)!important;letter-spacing:-.035em!important;line-height:.95}
.card,.match-entry,.player{transition:border-color .2s,transform .2s}
.card:hover,.match-entry:hover,.player:hover{border-color:#e92d4d70!important}
.tablewrap{box-shadow:0 15px 40px #0004}
@media(max-width:600px){
.header .head{padding:10px 0 5px!important}
.home{padding-top:47px!important;min-height:auto!important;padding-bottom:52px!important}
.home:before{font-size:65vw;top:14%;right:3%}
.home .eyebrow{font-size:8px!important;padding:8px 10px}
.hero-title{font-size:clamp(67px,16vw,104px)!important;line-height:.8!important;margin:37px 0 23px!important}
.subtitle{font-size:13px!important;max-width:320px!important}
.legend-hero-actions{gap:8px;margin:22px 0 34px}
.legend-hero-actions button{padding:12px 13px;font-size:10px;flex:1}
.legend-divider{font-size:9px}
.tiles{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:9px!important}
.tile{min-height:158px!important;padding:14px!important}
.tile h2{font-size:23px!important}
.tile p{font-size:10px!important}
.section .title{font-size:clamp(44px,12vw,66px)!important}
}
@media(prefers-reduced-motion:reduce){.tile,.legend-hero-actions button{transition:none!important}}
`;


type TwitchVideo={id:string;title:string;url:string;thumbnail_url:string;duration:string;created_at:string};
function VideosClips(){
 const [videos,setVideos]=useState<TwitchVideo[]>([]);
 const [status,setStatus]=useState('Cargando directos…');
 const [selected,setSelected]=useState<TwitchVideo|null>(null);
 const refresh=()=>{setStatus('Cargando directos…');fetch('/api/twitch/videos').then(async r=>{const d=await r.json();if(!r.ok)throw new Error(d.detail||'Error de Twitch');setVideos(d.videos||[]);setStatus(d.videos?.length?'':'No hay directos guardados disponibles.');}).catch(e=>setStatus(String(e.message)))};
 useEffect(()=>{refresh()},[]);
 return <div><div className="card" style={{marginBottom:20}}><div className="tag">INTOCABLES STUDIO · TWITCH</div><h3>Últimos directos</h3><p>Archivo oficial del club. Selecciona un directo para reproducirlo.</p><button className="account-btn" onClick={refresh}>Actualizar directos</button> <a className="back" href="https://www.twitch.tv/losintocablesfc" target="_blank" rel="noreferrer">Canal oficial ↗</a></div>{status&&<p className="note" role="status">{status}</p>}{selected&&<div className="card" style={{marginBottom:20}}><h3>{selected.title}</h3><iframe title={selected.title} src={'https://player.twitch.tv/?video='+encodeURIComponent(selected.id)+'&parent='+encodeURIComponent(window.location.hostname)+'&autoplay=false'} style={{width:'100%',aspectRatio:'16/9',border:0}} allowFullScreen/><p>Abre el directo en Twitch para crear un clip oficial, si está permitido. Para editar y exportar un archivo local, usa Clip Studio más abajo.</p><a className="account-btn" href={selected.url} target="_blank" rel="noreferrer">Abrir en Twitch ↗</a></div>}<div className="cards">{videos.map(v=><article className="card" key={v.id}>{v.thumbnail_url&&<img alt="" loading="lazy" style={{width:'100%',aspectRatio:'16/9',objectFit:'cover',borderRadius:8}} src={v.thumbnail_url.replace('%{width}','640').replace('%{height}','360')}/>}<div className="tag">{v.duration} · {new Date(v.created_at).toLocaleDateString('es-ES')}</div><h3>{v.title}</h3><button className="account-btn" onClick={()=>{setSelected(v);window.scrollTo(0,0)}}>Ver directo</button></article>)}</div></div>
}

function MediaHub({players,competitions}:{players:string[][];competitions:import('react').ComponentProps<typeof BroadcastStudio>['competitions']}){
 const [tab,setTab]=useState('clips');
 const tabs=[['clips','01','Clip Studio','Edición de vídeo y detección de goles'],['broadcast','02','Broadcast','Previas y alineaciones animadas'],['season','03','Season Reveal','Presentación oficial de plantilla'],['graphics','04','Media Studio','Diseños para redes sociales'],['twitch','05','Twitch','Archivo de directos']];
 return <section><div style={{background:'linear-gradient(125deg,#101117,#30261b)',border:'1px solid #d4ad6555',borderRadius:18,padding:24,marginBottom:20}}><div style={{color:'#d4ad65',letterSpacing:4,fontSize:12}}>LOS INTOCABLES FC / CREATIVE DEPARTMENT</div><h2 style={{fontSize:'clamp(28px,5vw,52px)',margin:'12px 0'}}>MEDIA HUB</h2><p>Producción audiovisual y comunicación oficial del club.</p><div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',gap:10}}>{tabs.map(([id,n,title,desc])=><button key={id} onClick={()=>setTab(id)} style={{textAlign:'left',padding:14,borderRadius:10,border:'1px solid '+(tab===id?'#d4ad65':'#ffffff22'),background:tab===id?'#d4ad6522':'#101117',color:'white'}}><small style={{color:'#d4ad65'}}>{n}</small><strong style={{display:'block',margin:'8px 0'}}>{title}</strong><small>{desc}</small></button>)}</div></div>{tabs.map(([id])=><div key={id} hidden={tab!==id}>{id==='clips'?<ClipEditor/>:id==='broadcast'?<BroadcastStudio players={players} competitions={competitions}/>:id==='season'?<SeasonReveal players={players}/>:id==='graphics'?<MediaStudio players={players}/>:<VideosClips/>}</div>)}</section>
}


const professionalStyle=`
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
.app{font-family:Manrope,Inter,system-ui,sans-serif;background:radial-gradient(ellipse at 90% 0%,#38121c 0%,transparent 38%),#0b0c10!important}
.wrap{width:min(1320px,calc(100% - 64px))!important}
.header{background:#101116f5!important;border-bottom:1px solid #ffffff20!important}
.header .head{display:flex!important;flex-wrap:wrap;gap:12px!important;padding:16px 0!important;min-height:0}
.header .logo{font-size:23px!important;letter-spacing:.01em!important}
.header .menu{display:flex!important;flex:1 0 100%;order:3;gap:6px;overflow-x:auto;flex-wrap:nowrap!important;padding:0!important}
.header .menu button{flex:0 0 auto;white-space:nowrap;border-radius:4px;padding:10px 15px!important;color:#c1c3cc;background:transparent;font-size:12px!important}
.header .menu button.selected{background:#25232b!important;color:white;border-bottom:2px solid #e63850}
.header .account-actions{width:auto!important;margin-left:auto}
.home{padding-top:64px!important;min-height:0!important}
.home:before{content:'LI'!important;font-size:clamp(180px,30vw,460px)!important;right:4%!important;top:3%!important;color:#ffffff06!important}
.hero-title{font-size:clamp(60px,10vw,148px)!important;line-height:.9!important;letter-spacing:-.025em!important;margin:28px 0!important}
.hero-title span{color:#f04459!important;text-shadow:none!important}
.home .eyebrow{border-radius:4px!important;background:#20161c!important}
.subtitle{max-width:620px!important;color:#c3c4ce!important}
.legend-divider{margin-top:42px!important}
.tiles{grid-template-columns:repeat(3,minmax(0,1fr))!important;gap:16px!important}
.tile{min-height:190px!important;border-radius:6px!important;background:linear-gradient(145deg,#20212a,#14151b)!important;border:1px solid #ffffff20!important;padding:24px!important}
.tile:before{background:#ef4057!important}
.tile:after{pointer-events:none}
.tile h2{font-size:clamp(25px,3vw,36px)!important}
.tile p{color:#bfc0ca!important;font-size:12px!important}
.section .title{font-size:clamp(44px,6vw,80px)!important}
.card,.player,.match-entry,.lineup-roster,.kit-editor,.match-summary>div{background:linear-gradient(145deg,#1c1e26,#14151b)!important;border:1px solid #ffffff20!important;border-radius:8px!important;box-shadow:0 8px 24px #0002!important}
.player{min-height:92px!important}.player .num{font-size:42px!important}
.standings th{background:#252630!important;color:#d0d1db!important;letter-spacing:.06em}
.standings td{padding:16px 14px}.standings tbody tr:nth-child(even):not(.club-row){background:#ffffff04}
.club-row{background:#a6223b35!important;box-shadow:inset 3px 0 #f04459}
.match-filters button.chosen,.account-btn,.legend-hero-actions button:first-child{background:#c82742!important;color:white!important}
.account-muted{background:#252630!important}
.match-stat-grid>div,.match-facts>div{background:#242630!important}
button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid #ff8394;outline-offset:3px}
.footer{padding:24px 0!important}
@media(max-width:850px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))!important}.wrap{width:calc(100% - 36px)!important}}
@media(max-width:600px){.wrap{width:calc(100% - 28px)!important}.header .head{gap:8px!important;padding:10px 0!important}.header .logo{font-size:14px!important}.header .account-actions{width:auto!important}.header .menu button{font-size:11px!important;padding:9px 10px!important}.home{padding-top:36px!important}.hero-title{font-size:clamp(48px,12vw,76px)!important}.tile{min-height:145px!important;padding:14px!important}.tile h2{font-size:23px!important}.tile p{font-size:11px!important}.player{min-height:74px!important}.player .num{font-size:32px!important}.section .title{font-size:44px!important}}
@media(max-width:350px){.tiles{grid-template-columns:1fr!important}}
@media(prefers-reduced-motion:reduce){.app *{transition:none!important;animation:none!important}}
`;


const clubEditorialStyle=`
.app{background:#f3f2ef!important;color:#191b20}
.header{background:#111217!important;color:white;border-bottom:4px solid #b91f36!important}
.header .menu button.selected{background:transparent!important;border-bottom:3px solid #ed4358}
.home{padding-top:28px!important}
.home:before,.home:after{display:none!important}
.club-hero{position:relative;isolation:isolate;overflow:hidden;background:linear-gradient(110deg,#111217 15%,#29232b 70%,#86182c);color:white;padding:clamp(28px,6vw,90px);min-height:380px;display:flex;flex-direction:column;justify-content:center;border-bottom:6px solid #bf233b}
.club-hero:after{content:'';position:absolute;inset:0;z-index:-1;background:repeating-linear-gradient(120deg,transparent 0 70px,#ffffff08 71px 72px);pointer-events:none}
.club-hero .hero-title{font-size:clamp(58px,9vw,125px)!important;margin:24px 0!important;line-height:.86!important}
.club-hero .hero-title span{color:white!important}
.club-hero .subtitle{color:#e0dce1!important;margin-bottom:12px!important}
.club-hero .legend-hero-actions{margin-bottom:0}
.club-hero .eyebrow{align-self:flex-start;background:transparent!important;border:0!important;padding:0!important;color:#ff9baa!important}
.club-competitions{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));background:#fff;border:1px solid #dedde0;margin:24px 0 40px}
.club-competitions button{background:white;border:0;border-right:1px solid #dedde0;color:#17191e;text-align:left;padding:22px;min-width:0}
.club-competitions button:last-child{border-right:0}
.club-competitions small{display:block;color:#9e2034;font-weight:800;font-size:10px;letter-spacing:.08em;margin-bottom:8px}
.club-competitions strong{display:block;font-size:17px}
.legend-divider{color:#333!important;font-size:13px!important;letter-spacing:.1em!important}
.legend-divider:after{background:#ccc!important}
.tiles{gap:18px!important}
.tile{background:#fff!important;color:#191b20!important;border:1px solid #dedde0!important;border-radius:0!important;min-height:160px!important;box-shadow:none!important}
.tile h2{color:#191b20!important}
.tile p{color:#555861!important}
.tile:after{display:none!important}
.section .title{color:#191b20!important;border-bottom:3px solid #b91f36;padding-bottom:18px}
.section .eyebrow{color:#a51b32!important}
.section>.back{color:#333!important}
.section>.cards>.card,.section>.players>.player{background:white!important;color:#191b20!important;border:1px solid #dedde0!important;border-radius:0!important}
.section>.cards>.card h3,.section>.players>.player strong{color:#191b20!important}
.section>.cards>.card p,.section>.players>.player small{color:#555861!important}
.section>.cards>.card .back{color:#a51b32!important}
.section>.players>.player .num{color:#a51b32!important}
.section .tablewrap{background:#fff!important;color:#191b20;border:1px solid #dedde0;border-radius:0}
.section .standings th{background:#191b20!important;color:#fff!important}
.section .standings td{border-color:#e4e3e5!important}
.section .club-row{background:#f9e3e7!important}
.section .standings-caption{color:#555861!important}
.section .note{background:#fff!important;color:#333!important;border-left:3px solid #b91f36!important}
.match-center,.lineup-layout{color:#fff}
.match-center .note{color:#333!important}
.lineup-controls label,.lineup-help{color:#444!important}
.footer{background:#111217!important;color:#fff!important}
@media(max-width:600px){.club-hero{min-height:300px;padding:24px}.club-hero .hero-title{font-size:clamp(44px,11vw,70px)!important}.club-competitions{grid-template-columns:1fr;margin:14px 0 24px}.club-competitions button{padding:14px;border-right:0;border-bottom:1px solid #dedde0}.club-competitions button:last-child{border-bottom:0}.club-competitions strong{font-size:14px}.tile{min-height:125px!important}}
`;


const interactiveClubStyle=`
@keyframes clubEnter{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
@keyframes clubSweep{from{transform:translateX(-130%) skewX(-20deg)}to{transform:translateX(260%) skewX(-20deg)}}
@keyframes clubPulse{0%,100%{opacity:.55}50%{opacity:1}}
@media(prefers-reduced-motion:no-preference){
.app .home,.app .section{animation:clubEnter .38s cubic-bezier(.2,.8,.2,1) both!important}
.app .tile,.app .player,.app .card,.app .match-entry,.app .club-competitions button,.app .account-btn,.app .menu button,.app .legend-hero-actions button{transition:transform .22s cubic-bezier(.2,.8,.2,1),box-shadow .22s,background-color .22s,border-color .22s,color .22s!important}
.app .tile:active,.app .club-competitions button:active,.app .account-btn:active,.app .menu button:active,.app .legend-hero-actions button:active{transform:scale(.97)!important}
.app .tile{animation:clubEnter .45s both!important}
.app .tile:nth-child(2){animation-delay:.045s!important}.app .tile:nth-child(3){animation-delay:.09s!important}.app .tile:nth-child(4){animation-delay:.135s!important}.app .tile:nth-child(5){animation-delay:.18s!important}.app .tile:nth-child(6){animation-delay:.225s!important}
.app .tile-top span{display:inline-block;transition:transform .25s!important}
.app .club-hero .eyebrow:before{content:'';display:inline-block;width:7px;height:7px;background:#ff7287;border-radius:50%;margin-right:9px;animation:clubPulse 2.4s infinite!important}
.app .club-hero .hero-title{animation:clubEnter .65s both!important}
.app .club-hero .subtitle{animation:clubEnter .65s .08s both!important}
.app .club-hero .legend-hero-actions{animation:clubEnter .65s .16s both!important}
.app .match-expanded{animation:clubEnter .25s both!important}
@media(hover:hover){.app .tile:hover{transform:translateY(-5px)!important;box-shadow:0 12px 30px #18141a19!important}.app .tile:hover .tile-top span{transform:translate(3px,-3px)}.app .player:hover,.app .card:hover{transform:translateY(-3px)!important;box-shadow:0 10px 24px #0002!important}.app .club-competitions button:hover{background:#fbecef!important}.app .menu button:hover{background:#ffffff12!important}.app .legend-hero-actions button:hover,.app .account-btn:hover{transform:translateY(-2px)!important}}
}
.app .menu button{position:relative}
.app .menu button:after{content:'';position:absolute;bottom:0;left:12px;right:12px;height:2px;background:#f04459;transform:scaleX(0);transition:transform .2s}
.app .menu button:hover:after,.app .menu button.selected:after{transform:scaleX(1)}
`;

function App(){
 const [players,setPlayers]=useState<string[][]>(initialPlayers);
 useEffect(()=>{fetch('/api/roster',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('Plantilla no disponible');return r.json()}).then(d=>{if(Array.isArray(d.players))setPlayers(d.players)}).catch(()=>{});},[]);
 const [page,setPage]=useState<Page>('inicio');
 const [comps,setComps]=useState<Competition[]>([]);
 const [loading,setLoading]=useState(true);
 const [account,setAccount]=useState<{logged_in:boolean;username:string|null;is_admin:boolean}>({logged_in:false,username:null,is_admin:false});
 useEffect(()=>{fetch('/api/auth/me',{credentials:'same-origin'}).then(r=>r.json()).then(setAccount).catch(()=>{})},[]);
 useEffect(()=>{fetch('/api/competitions').then(r=>{if(!r.ok)throw new Error('API unavailable');return r.json()}).then(d=>setComps(Array.isArray(d.competitions)?d.competitions:[])).catch(()=>setComps([])).finally(()=>setLoading(false))},[]);
 const go=(p:Page)=>{setPage(p);window.scrollTo(0,0)};
 const names:[string,string][]=[['afj','AFJ · 4ª DIVISIÓN'],['vpg','VPG · 5ª DIVISIÓN'],['bronze','VPG · BRONZE ZERO']];
 return <div className="app"><style>{style}</style><style>{eliteStyle}</style><style>{legendaryStyle}</style><style>{professionalStyle}</style><style>{clubEditorialStyle}</style><style>{interactiveClubStyle}</style><header className="header"><div className="wrap head"><a href="#" className="logo" onClick={e=>{e.preventDefault();go('inicio')}}><span className="shield">LI</span> LOS INTOCABLES <em>FC 27</em></a><div className="account-actions">{account.logged_in?<><span className="account-name">👤 {account.username}</span>{account.is_admin&&<a className="account-btn" href="/admin">Panel de control</a>}<a className="account-btn account-muted" href="/logout">Salir</a></>:<a className="account-btn" href="/login">Iniciar sesión</a>}</div><nav className="menu" aria-label="Navegación principal"><button className={page==='inicio'?'selected':''} onClick={()=>go('inicio')}>Inicio</button>{links.map(x=><button key={x.id} className={page===x.id?'selected':''} onClick={()=>go(x.id)}>{x.name}</button>)}</nav></div></header>
 {page==='inicio'?<main className="wrap home"><div className="club-hero"><div className="eyebrow">EST. 2026 <span style={{margin:"0 12px",opacity:.4}}> / </span> CLUBES PRO · FC 27</div><h1 className="hero-title">LOS <span>INTOCABLES.</span></h1><p className="subtitle">Bienvenido a la web oficial de Los Intocables FC. Sigue al equipo, consulta los resultados y descubre nuestra plantilla.</p><div className="legend-hero-actions"><button onClick={()=>go("partidos")}>EXPLORAR PARTIDOS ↗</button><button onClick={()=>go("plantilla")}>CONOCE AL EQUIPO</button></div></div><div className="club-competitions">{names.map(([id,name])=><button key={id} onClick={()=>go("clasificaciones")}><small>COMPETICIÓN OFICIAL</small><strong>{name}</strong></button>)}</div><div className="legend-divider">EXPLORA EL CLUB</div><div className="tiles">{links.map(x=><button className="tile" key={x.id} onClick={()=>go(x.id)}><div className="tile-top"><span>↗</span></div><h2>{x.name}</h2><p>{x.description}</p></button>)}</div></main>:
 <main key={page} className="wrap section"><button className="back" onClick={()=>go('inicio')}>← Volver al inicio</button><div className="eyebrow" style={{marginTop:35}}>Los Intocables · FC 27</div><h1 className="title">{titles[page]}</h1>
 {page==='plantilla'?<div className="players">{players.map(([name,pos,num],i)=><div className="player" key={i}><span className="num">{num}</span><div><strong>{name}</strong><small>{pos}</small></div></div>)}</div>:
 page==='media'?<MediaHub players={players} competitions={comps}/>:page==='season'?<SeasonReveal players={players}/>:page==='broadcast'?<BroadcastStudio players={players} competitions={comps}/>:
 page==='videos'?<><VideosClips/><ClipEditor/></>:
 page==='alineacion'?<Lineup players={players}/>:
 page==='competiciones'?<div className="cards">{names.map(([id,name])=>{const c=comps.find(x=>x.id===id);return <article className="card" key={id}><div className="tag">COMPETICIÓN</div><h3>{name}</h3><p>{loading?'Cargando información…':c?.standings?.length?'Clasificación disponible: '+c.standings.length+' equipos.':'Clasificación pendiente de datos verificados.'}</p><button className="back" onClick={()=>go('clasificaciones')}>Ver clasificaciones →</button></article>})}</div>:
 page==='partidos'?<MatchCenter/>:
 <>{names.map(([id,name])=>{const c=comps.find(x=>x.id===id);return <section key={id} style={{marginBottom:42}}><h2 style={{fontFamily:'Barlow Condensed',fontSize:34,marginBottom:15}}>{name}</h2>{c?.standings?.length?<Standings competition={c}/>:<div className="note">{loading?'Cargando clasificación…':'Clasificación pendiente de datos verificados.'} <a href={id==='afj'?'https://www.eafcstats.es/competitions/259':id==='vpg'?'https://virtualprogaming.com/league/quinta-division-c':'https://virtualprogaming.com/league/superliga-zero-spain'} target="_blank" rel="noreferrer">Fuente oficial ↗</a></div>}</section>})}</>}

 </main>}
 <XNews/><footer className="footer"><div className="wrap"><strong>LOS INTOCABLES FC 27</strong><span>AFJ 4ª · VPG 5ª · BRONZE ZERO</span></div></footer></div>
}
createRoot(document.getElementById('root')!).render(<App />);
