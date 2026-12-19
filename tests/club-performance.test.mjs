import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from 'typescript';
const source=readFileSync(new URL('../src/clubPerformanceData.ts',import.meta.url),'utf8');
const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
const {normalizeArchive,summarize,ownPlayers,leaderTotals,filterMatches,playerTotals}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const trial=(id,time,gf,ga,details={},league='vpg')=>({id,played_at:time,opponent:'Fixture test',home_goals:gf,away_goals:ga,details,league});
test('archive scores and duplicate IDs, excludes missing or malformed scores',()=>{
 const rows=normalizeArchive([
  trial('one','2026-12-01T22:00:00Z','3','0'),
  trial('one','2026-12-01T22:00:00Z',null,null),
  trial('two','2026-12-02T22:00:00Z',2,2),
  trial('three','2026-12-03T22:00:00Z',0,1),
  trial('four','2026-12-04T22:00:00Z','',0),
  trial('five','2026-12-05T22:00:00Z',true,1),
  trial('six','invalid',5,0)
 ]);
 const s=summarize(rows);
 assert.equal(rows.length,5); assert.equal(s.done.length,3);
 assert.deepEqual([s.wins,s.draws,s.losses,s.gf,s.ga,s.winRate,s.cleanSheets,s.longest],[1,1,1,5,3,33,1,1]);
 assert.equal(s.biggestWin.id,'one');
});
test('no fabricated record or streak when dates lack reliable order',()=>{
 assert.equal(summarize([]).winRate,null);
 assert.equal(summarize([]).biggestWin,null);
 const rows=normalizeArchive([trial('a','2026-12-01',2,1),trial('b','2026-12-01T22:00:00Z',0,1)]);
 assert.equal(summarize(rows).longest,null);
 assert.equal(summarize(rows).done.length,2);
});
test('only own players, no opponent or duplicate counted, and unknown stats stay unknown',()=>{
 const rows=normalizeArchive([
  trial('a','2026-12-01',3,0,{players:[{clubId:'5360',playername:'TestA',goals:'3',rating:'9.0'},{club_id:5360,playerName:'testa',goals:99},{clubId:'8',name:'Rival',goals:99},{name:'Unresolved',goals:99}]}),
  trial('b','2026-12-02',1,0,{ea:{players:{'5360':{'11':{playername:'TestA',assists:1,rating:0}},'8':{'99':{name:'Rival',goals:99}}}}}),
  trial('c','2026-12-03',null,null,{players:[{clubId:'5360',name:'TestA',goals:0,rating:8},{clubId:'5360',name:'NoData'}]})
 ]);
 assert.equal(ownPlayers(rows[2]).length,1);
 const results=leaderTotals(rows);
 const p=results.find(p=>p.name.toLowerCase()==='testa');
 assert.deepEqual([p.games,p.goals,p.goalGames,p.assists,p.assistGames,p.rating,p.ratings,p.hatTricks],[3,3,2,1,1,8.5,2,1]);
 assert.equal(results.length,2);
 assert.equal(results.find(p=>p.name==='NoData').rating,null);
 assert.equal(results.find(p=>p.name==='NoData').goalGames,0);
});
test('competition and time filters are independent and combine',()=>{
 const rows=normalizeArchive([trial('a','2026-12-01',1,0),trial('b','2026-12-17',1,0,{},'afj'),trial('c','2026-12-18',1,0)]);
 assert.deepEqual(filterMatches(rows,'vpg','7',Date.parse('2026-12-19')).map(m=>m.id),['c']);
 assert.equal(filterMatches(rows,'all','all').length,3);
});
test('verified archive snapshot currently present in repository',()=>{
 const rows=normalizeArchive(JSON.parse(readFileSync(new URL('../data/match_history.json',import.meta.url),'utf8')));
 assert.ok(rows.length>=15);
 const s=summarize(rows);
 assert.equal(s.wins+s.draws+s.losses,s.done.length);
 assert.ok(s.gf>=0&&s.ga>=0);
});
test('player records: valid 0 is distinct from missing',()=>{
 const p=playerTotals('Test',[{game:{id:'1',played_at:'2026-12-01',opponent:'Test'},p:{goals:0,assists:'',rating:10}}]);
 assert.equal(p.goals,0); assert.equal(p.goalGames,1); assert.equal(p.assistGames,0); assert.equal(p.maxRating,10);
});
