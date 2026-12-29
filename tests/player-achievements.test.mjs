import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from 'typescript';
const transpile=(path)=>ts.transpileModule(readFileSync(new URL(path,import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
const dataUrl=(code)=>'data:text/javascript;base64,'+Buffer.from(code).toString('base64');
const base=dataUrl(transpile('../src/clubPerformanceData.ts'));
const {archiveDefinitions,aggregateDefinitions,buildMembers,evaluate,rankMembers}=await import(dataUrl(transpile('../src/playerAchievementsData.ts').replace("'./clubPerformanceData'",JSON.stringify(base)).replace('"./clubPerformanceData"',JSON.stringify(base))));
const match=(id,day,players,home_goals=3,away_goals=0,league='vpg')=>({id,played_at:'2026-12-'+day+'T22:00:00Z',opponent:'Prueba',home_goals,away_goals,league,details:{players}});
const player=(fields={})=>({clubId:5360,playername:'FC27_Test',...fields});
const by=(list,id)=>list.find(a=>a.id===id);
test('many unique objectives, explicit thresholds and XP',()=>{
 assert(archiveDefinitions.length>=110);assert(aggregateDefinitions.length>=60);
 for(const defs of [archiveDefinitions,aggregateDefinitions]){assert.equal(new Set(defs.map(a=>a.id)).size,defs.length);assert(defs.every(a=>a.target>0&&a.name&&a.description));}
});
test('FC27 club only, deduplicated match IDs and real numeric facts',()=>{
 const p=player({goals:'3',assists:'2',rating:'10',passesmade:'20',passattempts:'21',tacklesmade:'8',saves:'8',manofthematch:'1'});
 const a=match('a','10',[p,player({clubId:999,playername:'Rival',goals:99}),player({clubId:5360,playername:'fc27_test',goals:99})]);
 const b=match('b','11',[player({goals:0,assists:1,rating:8,manofthematch:'0'})],null,null);
 const members=buildMembers([a,a,b],[],[]);assert.equal(members.length,1);
 const m=members[0],wins=evaluate(m.archive,'archive');assert.equal(m.games,2);assert.equal(m.archive.goals.value,3);assert.equal(m.archive.assists.value,3);assert.equal(m.archive.wins.value,1);assert.equal(m.archive.teamClean.value,1);assert.equal(m.archive.mvp.value,1);assert.equal(m.archive.passAccuracy.value,1);assert.equal(by(wins,'hatTricks-1').earned,true);assert.equal(by(wins,'maxGoals-4').earned,false);assert.equal(by(wins,'maxRating-9.5').earned,true);assert.equal(by(wins,'interceptions-10').value,null);assert.equal(by(wins,'goals-1').xp,10);
});
test('no data never generates unlocks; unavailable team score is not a loss or clean sheet',()=>{
 const [m]=buildMembers([match('a','01',[player({rating:'0',goals:'',saves:null})],null,null,null)],[],[]);
 assert.equal(m.archive.goals,undefined);assert.equal(m.archive.rating10,undefined);assert.equal(m.archive.wins,undefined);assert.equal(m.archive.teamClean,undefined);assert.equal(m.archive.mvp,undefined);assert.equal(m.archive['league-vpg'],undefined);
 assert(evaluate(m.archive,'archive').filter(a=>a.earned).every(a=>a.metric==='games'));
});
test('career/season data are separate, case-insensitive identities, no inferred wins from percentage',()=>{
 const career=[{name:'FC27_TEST',gamesPlayed:'150',goals:'28',assists:30,cleanSheetsGK:10,manOfTheMatch:5,winRate:50}];const season=[{name:'fc27_test',gamesPlayed:12,goals:2,assists:5}];
 const [m]=buildMembers([match('a','02',[player({goals:3})])],career,season);assert.equal(m.archive.goals.value,3);assert.equal(m.career.goals.value,28);assert.equal(m.season.goals.value,2);assert.equal(m.career.wins,undefined);assert.equal(by(evaluate(m.career,'career'),'cleanGK-10').earned,true);assert.equal(by(evaluate(m.season,'season'),'goals-10').earned,false);
});
test('nested EA data and official flags',()=>{
 const game=match('nested','01',[]);game.details={ea:{players:{'5360':{'12':{playername:'Goalie',saves:'12'}},'999':{'1':{playername:'Rival',goals:99}}}}};
 const m=buildMembers([game],[],[]);assert.equal(m.length,1);assert.equal(by(evaluate(m[0].archive,'archive'),'maxSaves-12').earned,true);assert.equal(rankMembers(m,'career').length,0);
});
test('ranking only includes players with data for selected scope',()=>{
 const m=buildMembers([], [{name:'A',goals:100,gamesPlayed:100},{name:'B',goals:0,gamesPlayed:1}], [{name:'C',gamesPlayed:12}]);assert.deepEqual(rankMembers(m,'career').map(r=>r.member.name),['A','B']);assert.deepEqual(rankMembers(m,'season').map(r=>r.member.name),['C']);
});
