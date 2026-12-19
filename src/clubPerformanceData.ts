export type RawPlayer = Record<string, unknown>;
export type ArchivedMatch = {
  id: string; played_at: string; opponent: string; home_goals: number | null;
  away_goals: number | null; league: string | null; details?: Record<string, unknown>;
};
export type PlayedMatch = ArchivedMatch & {home_goals:number; away_goals:number};
export const leagueNames: Record<string, string> = {
  afj:'AFJ 4ª', vpg:'VPG 5ª', bronze:'Bronze Zero', friendly:'Amistosos', unassigned:'Sin clasificar',
};
const object = (v:unknown): v is Record<string,unknown> => v!==null && typeof v==='object' && !Array.isArray(v);
export const numberFrom = (p:RawPlayer, keys:string[]):number|null => {
  for(const key of keys){
    const value=p[key];
    if(typeof value!=='number' && (typeof value!=='string'||value.trim()===''))continue;
    const n=Number(value);
    if(Number.isFinite(n)&&n>=0)return n;
  }
  return null;
};
const score=(value:unknown):number|null=>{
  const n=numberFrom({value},['value']);
  return n!==null&&Number.isInteger(n)&&n<=99?n:null;
};
export function normalizeArchive(input:unknown):ArchivedMatch[]{
  if(!Array.isArray(input))throw new Error('Archivo inválido');
  const map=new Map<string,ArchivedMatch>();
  for(const raw of input){
    if(!object(raw)||raw.id==null||typeof raw.played_at!=='string'||!Number.isFinite(Date.parse(raw.played_at)))continue;
    const m:ArchivedMatch={id:String(raw.id),played_at:raw.played_at,opponent:String(raw.opponent||'Rival sin identificar'),home_goals:score(raw.home_goals),away_goals:score(raw.away_goals),league:typeof raw.league==='string'&&raw.league?raw.league:null,details:object(raw.details)?raw.details:{}};
    const old=map.get(m.id);
    // Duplicate IDs should never inflate totals; keep any existing player/score evidence.
    if(old){
      const richer=ownPlayers(m).length>=ownPlayers(old).length?m:old;
      map.set(m.id,{...old,...richer,home_goals:richer.home_goals??old.home_goals??m.home_goals,away_goals:richer.away_goals??old.away_goals??m.away_goals});
    }else map.set(m.id,m);
  }
  return [...map.values()].sort((a,b)=>Date.parse(b.played_at)-Date.parse(a.played_at)||b.id.localeCompare(a.id));
}
export function ownPlayers(match:ArchivedMatch):RawPlayer[]{
  const d=match.details||{};
  const fromList=Array.isArray(d.players)?d.players.filter((p):p is RawPlayer=>object(p)&&String(p.clubId??p.club_id??'')==='5360'):[];
  const ea=object(d.ea)&&object(d.ea.players)?d.ea.players:{};
  const fromEA=object(ea['5360'])?Object.entries(ea['5360']).flatMap(([id,p])=>object(p)?[{...p,playerId:id}]:[]):[];
  const seen=new Set<string>();
  return (fromList.length?fromList:fromEA).filter(p=>{
    const key=playerName(p).toLowerCase();
    if(!key||seen.has(key))return false;
    seen.add(key);return true;
  });
}
export const playerName=(p:RawPlayer)=>String(p.playername??p.playerName??p.name??p.playerId??'').trim();
export const played=(matches:ArchivedMatch[]):PlayedMatch[]=>matches.filter((m):m is PlayedMatch=>m.home_goals!==null&&m.away_goals!==null);
export const result=(m:PlayedMatch):'V'|'E'|'D'=>m.home_goals>m.away_goals?'V':m.home_goals===m.away_goals?'E':'D';
export const rating=(p:RawPlayer)=>{
  const n=numberFrom(p,['rating','ratingValue','matchRating']);
  return n!==null&&n>0&&n<=10?n:null;
};
export const goals=(p:RawPlayer)=>numberFrom(p,['goals','goalsScored']);
export const assists=(p:RawPlayer)=>numberFrom(p,['assists']);
export function summarize(matches:ArchivedMatch[]){
  const done=played(matches);
  const wins=done.filter(m=>result(m)==='V').length;
  const draws=done.filter(m=>result(m)==='E').length;
  const losses=done.length-wins-draws;
  const gf=done.reduce((sum,m)=>sum+m.home_goals,0),ga=done.reduce((sum,m)=>sum+m.away_goals,0);
  let current=0,longest=0;
  for(const m of [...done].reverse()){current=result(m)==='V'?current+1:0;longest=Math.max(longest,current);}
  // A date-only match cannot be chronologically ordered against another
  // match on the same calendar day. Do not claim a precise streak then.
  const dayGroups=new Map<string,PlayedMatch[]>();
  for(const m of done){
    const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid'}).format(new Date(m.played_at));
    const group=dayGroups.get(day)||[];group.push(m);dayGroups.set(day,group);
  }
  const streakKnown=![...dayGroups.values()].some(group=>group.length>1&&group.some(m=>/^\d{4}-\d{2}-\d{2}$/.test(m.played_at)));
  const biggestWin=done.filter(m=>result(m)==='V').reduce<PlayedMatch|null>((best,m)=>!best||m.home_goals-m.away_goals>best.home_goals-best.away_goals?m:best,null);
  return {done,wins,draws,losses,gf,ga,winRate:done.length?Math.round(wins/done.length*100):null,cleanSheets:done.filter(m=>m.away_goals===0).length,longest:streakKnown?longest:null,biggestWin};
}
export type PlayerLine={game:{id:string;played_at:string;opponent:string};p:RawPlayer};
export type PlayerTotals={name:string;games:number;goals:number;goalGames:number;assists:number;assistGames:number;rating:number|null;ratings:number;hatTricks:number;maxRating:number|null};
export function playerTotals(name:string,lines:PlayerLine[]):PlayerTotals{
  const gs=lines.map(l=>goals(l.p)).filter((v):v is number=>v!==null);
  const as=lines.map(l=>assists(l.p)).filter((v):v is number=>v!==null);
  const rs=lines.map(l=>rating(l.p)).filter((v):v is number=>v!==null);
  return {name,games:lines.length,goals:gs.reduce((a,b)=>a+b,0),goalGames:gs.length,assists:as.reduce((a,b)=>a+b,0),assistGames:as.length,rating:rs.length?rs.reduce((a,b)=>a+b,0)/rs.length:null,ratings:rs.length,hatTricks:gs.filter(g=>g>=3).length,maxRating:rs.length?Math.max(...rs):null};
}
export function leaderTotals(matches:ArchivedMatch[]){
  const groups=new Map<string,{name:string;lines:PlayerLine[]}>();
  for(const game of matches)for(const p of ownPlayers(game)){
    const name=playerName(p),key=name.toLowerCase();
    const group=groups.get(key)||{name,lines:[]};
    group.lines.push({game,p});groups.set(key,group);
  }
  return [...groups.values()].map(({name,lines})=>playerTotals(name,lines));
}
export function filterMatches(matches:ArchivedMatch[],league:string,days:string,now=Date.now()){
  const cutoff=days==='all'?-Infinity:now-Number(days)*86400000;
  return matches.filter(m=>(league==='all'||(m.league||'unassigned')===league)&&Date.parse(m.played_at)>=cutoff);
}
