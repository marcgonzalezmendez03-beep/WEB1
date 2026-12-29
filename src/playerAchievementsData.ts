import {type ArchivedMatch,type RawPlayer,normalizeArchive,ownPlayers,playerName,numberFrom,rating,goals,assists,leagueNames} from './clubPerformanceData';

export type Scope='archive'|'career'|'season';
export type Rarity='Bronce'|'Plata'|'Oro'|'Élite'|'Leyenda';
export type Category='Trayectoria'|'Ataque'|'Creación'|'Defensa'|'Portería'|'Rendimiento'|'Equipo'|'Especiales';
export const rarities:Rarity[]=['Bronce','Plata','Oro','Élite','Leyenda'];
export const categories:Category[]=['Trayectoria','Ataque','Creación','Defensa','Portería','Rendimiento','Equipo','Especiales'];
export const points:Record<Rarity,number>={Bronce:10,Plata:25,Oro:50,'Élite':100,Leyenda:200};
export type Definition={id:string;name:string;description:string;category:Category;rarity:Rarity;metric:string;target:number};
export type Evidence={value:number;date?:string;opponent?:string};
export type Metrics=Record<string,Evidence|undefined>;
export type Achievement=Definition&{value:number|null;earned:boolean;xp:number;date?:string;opponent?:string};
export type Member={key:string;name:string;archive:Metrics;career:Metrics;season:Metrics;games:number};
const set=(m:Metrics,key:string,value:number|null,date?:string,opponent?:string)=>{if(value!==null&&Number.isFinite(value)&&value>=0)m[key]={value,date,opponent};};
const add=(m:Metrics,key:string,value:number|null)=>{if(value!==null)set(m,key,(m[key]?.value??0)+value);};
const max=(m:Metrics,key:string,value:number|null,game:ArchivedMatch)=>{if(value!==null&&(!m[key]||value>m[key]!.value))set(m,key,value,game.played_at,game.opponent);};
const count=(m:Metrics,key:string,value:boolean|null)=>{if(value!==null)add(m,key,value?1:0);};
const n=(p:RawPlayer,...keys:string[])=>numberFrom(p,keys);
const identity=(s:string)=>s.trim().toLocaleLowerCase('en-US');
const cleanName=(p:RawPlayer)=>String(p.name??p.playername??p.playerName??'').trim();
const tiers=(metric:string,category:Category,verb:string,values:number[],names:string[]):Definition[]=>values.map((target,i)=>({id:metric+'-'+target,name:names[i],description:verb+' '+target.toLocaleString('es-ES'),category,rarity:rarities[Math.min(i,4)],metric,target}));
const one=(metric:string,category:Category,rarity:Rarity,name:string,description:string,target=1):Definition=>({id:metric+'-'+target,name,description,category,rarity,metric,target});
const series=[
 ...tiers('games','Trayectoria','Disputa partidos:',[1,10,25,100,250],['Debut Intocable','Uno más de la familia','Fiel al escudo','Centenario','Leyenda del club']),
 ...tiers('goals','Ataque','Marca goles:',[1,10,25,50,100],['Primer grito','Instinto goleador','Depredador','Bota de oro','Cazador de récords']),
 ...tiers('assists','Creación','Reparte asistencias:',[1,10,25,50,100],['El primer regalo','Generoso','Arquitecto','Maestro del último pase','Rey de las asistencias']),
 ...tiers('contributions','Ataque','Suma goles y asistencias:',[5,25,50,100,200],['Al ataque','Protagonista','Motor ofensivo','Amenaza total','Máquina de producir']),
 ...tiers('passes','Creación','Completa pases:',[50,250,1000,2500,5000],['Conexión inicial','El metrónomo','Dueño del balón','Director de orquesta','El cerebro']),
 ...tiers('tackles','Defensa','Gana entradas:',[10,50,100,250,500],['Sin miedo','Firme atrás','El muro','Guardián del área','Bastión eterno']),
 ...tiers('interceptions','Defensa','Registra intercepciones:',[10,30,75,150,300],['Anticipación','Lector de juego','Radar defensivo','Cortafuegos','Infranqueable']),
 ...tiers('saves','Portería','Realiza paradas:',[5,25,50,100,250],['Manos seguras','Salvador','Reflejos de acero','El cerrojo','Guantes legendarios']),
 ...tiers('shots','Ataque','Realiza tiros:',[10,50,100,250,500],['Punto de mira','Siempre preparado','Cañonero','Artillería pesada','Tirador incansable']),
 ...tiers('dribbles','Ataque','Completa regates:',[10,50,100,250,500],['Primer destello','Encara sin miedo','El mago','Rompecinturas','Ilusionista eterno']),
 ...tiers('wins','Equipo','Participa en victorias:',[1,10,25,75,150],['Sabor a victoria','Mentalidad ganadora','Los tres puntos','Mentalidad de campeón','ADN ganador']),
 ...tiers('mvp','Rendimiento','Consigue MVP oficiales:',[1,5,10,25,50],['Hombre del partido','Protagonista habitual','Brilla con luz propia','Estrella del club','Balón de leyenda']),
];
export const archiveDefinitions:Definition[]=[...series,
 ...tiers('teamClean','Equipo','Participa en partidos con portería a cero:',[1,5,10,25,50],['Puerta cerrada','Bloque sólido','Fortaleza','Muralla Intocable','La puerta imposible']),
 ...tiers('hatTricks','Ataque','Consigue hat-tricks (3+ goles):',[1,3,5,10,20],['Triplete','Coleccionista de balones','En racha','Pesadilla rival','Mr. Hat-trick']),
 ...tiers('rating8','Rendimiento','Obtén notas de 8,0 o más:',[1,5,15,30,75],['Buena actuación','Regularidad','Nivel premium','Impecable','Clase mundial']),
 ...tiers('rating10','Rendimiento','Obtén notas de 10,0:',[1,3,5,10,25],['Partido perfecto','Perfección repetida','Diez de oro','Inalcanzable','Sr. Perfección']),
 ...tiers('multiAssist','Creación','Da 2 o más asistencias en un partido, en ocasiones:',[1,3,5,10,20],['Doble servicio','Socio ideal','Repartidor de lujo','Fábrica de goles','Maestro de maestros']),
 ...tiers('goalAssist','Especiales','Marca y asiste en el mismo partido, en ocasiones:',[1,3,10,20,50],['Completo','Doble amenaza','Jugador total','Todoterreno','La fórmula perfecta']),
 ...tiers('activeDays','Trayectoria','Juega en días distintos de competición o amistosos:',[2,5,10,25,50],['Constancia','Siempre presente','Semana tras semana','Compromiso total','Sangre Intocable']),
 ...tiers('passAccuracy','Creación','Firma partidos con ≥90% de pases acertados (mín. 15 intentos):',[1,3,10,25,50],['Pase limpio','Precisión láser','Cirujano','Sin margen de error','El reloj suizo']),
 ...tiers('bigWins','Equipo','Participa en victorias por 3+ goles:',[1,5,10,25,50],['Golpe de autoridad','Dominio','Superioridad','Imperio','Poder Intocable']),
 one('maxGoals','Ataque','Plata','Doblete','Marca 2 goles en un partido',2),one('maxGoals','Ataque','Oro','Póker','Marca 4 goles en un partido',4),one('maxGoals','Ataque','Leyenda','Manita personal','Marca 5 goles en un partido',5),
 one('maxAssists','Creación','Oro','Trío de regalos','Da 3 asistencias en un partido',3),one('maxAssists','Creación','Élite','Servicio de gala','Da 4 asistencias en un partido',4),
 one('maxTackles','Defensa','Oro','El stopper','Gana 8 entradas en un partido',8),one('maxTackles','Defensa','Élite','Dueño del duelo','Gana 12 entradas en un partido',12),
 one('maxSaves','Portería','Oro','Héroe bajo palos','Registra 8 paradas en un partido',8),one('maxSaves','Portería','Élite','Modo imposible','Registra 12 paradas en un partido',12),
 one('maxPasses','Creación','Plata','Pase y recibe','Completa 30 pases en un partido',30),one('maxPasses','Creación','Élite','Control absoluto','Completa 60 pases en un partido',60),
 one('maxRating','Rendimiento','Oro','Noche de estrella','Obtén una valoración de 9,5 o más',9.5),
 ...(['afj','vpg','bronze'] as const).flatMap(league=>[one('league-'+league,'Trayectoria','Bronce','Debut '+leagueNames[league],'Juega un partido en '+leagueNames[league]),one('league-'+league,'Trayectoria','Oro','Habitual '+leagueNames[league],'Juega 10 partidos en '+leagueNames[league],10)]),
];
export const aggregateDefinitions:Definition[]=[...series,
 ...tiers('cleanDef','Defensa','EA registra porterías a cero como defensa:',[1,5,10,25,50],['Defensa de confianza','Cero grietas','Fuerte de atrás','Muro de oro','Defensa legendaria']),
 ...tiers('cleanGK','Portería','EA registra porterías a cero como portero:',[1,5,10,25,50],['La primera valla','Cerrojo seguro','Guardameta de oro','Fortaleza de guantes','El imbatible']),
];
export const definitionsFor=(scope:Scope)=>scope==='archive'?archiveDefinitions:aggregateDefinitions;
const flags=(p:RawPlayer,...keys:string[]):boolean|null=>{for(const key of keys){const v=p[key];if(v===true||v===1||v==='1'||v==='true')return true;if(v===false||v===0||v==='0'||v==='false')return false;}return null;};
function aggregate(p:RawPlayer):Metrics{
 const m:Metrics={};const fields:Record<string,string[]>={games:['gamesPlayed'],goals:['goals','goalsScored'],assists:['assists'],passes:['passesMade','passesCompleted'],tackles:['tacklesMade','tacklesWon'],interceptions:['interceptions'],saves:['saves'],shots:['shots'],dribbles:['dribbles','dribblesCompleted'],wins:['wins','gamesWon'],mvp:['manOfTheMatch'],cleanDef:['cleanSheetsDef'],cleanGK:['cleanSheetsGK']};
 for(const [key,keys] of Object.entries(fields))set(m,key,n(p,...keys));
 if(m.goals||m.assists)set(m,'contributions',(m.goals?.value??0)+(m.assists?.value??0));
 return m;
}
function addGame(m:Metrics,p:RawPlayer,g:ArchivedMatch,days:Set<string>){
 const gs=goals(p),as=assists(p),rs=rating(p),passes=n(p,'passesmade','passesCompleted','successfulPasses'),attempts=n(p,'passattempts','passAttempts'),tackles=n(p,'tacklesmade','tacklesWon'),saves=n(p,'saves');
 add(m,'games',1);add(m,'goals',gs);add(m,'assists',as);if(gs!==null||as!==null)add(m,'contributions',(gs??0)+(as??0));
 add(m,'passes',passes);add(m,'tackles',tackles);add(m,'interceptions',n(p,'interceptions'));add(m,'saves',saves);add(m,'shots',n(p,'shots','shotAttempts'));add(m,'dribbles',n(p,'dribblesCompleted','dribbles'));
 count(m,'mvp',flags(p,'manofthematch','manOfTheMatch','isManOfTheMatch','isMVP','isMotm'));
 count(m,'hatTricks',gs===null?null:gs>=3);count(m,'multiAssist',as===null?null:as>=2);count(m,'goalAssist',gs===null||as===null?null:gs>=1&&as>=1);
 count(m,'rating8',rs===null?null:rs>=8);count(m,'rating10',rs===null?null:rs===10);
 count(m,'passAccuracy',passes===null||attempts===null||passes>attempts?null:attempts>=15&&passes/attempts>=.9);
 if(g.home_goals!==null&&g.away_goals!==null){count(m,'wins',g.home_goals>g.away_goals);count(m,'teamClean',g.away_goals===0);count(m,'bigWins',g.home_goals-g.away_goals>=3);}
 for(const league of ['afj','vpg','bronze'])count(m,'league-'+league,g.league===null?null:g.league===league);
 for(const [key,value] of Object.entries({maxGoals:gs,maxAssists:as,maxTackles:tackles,maxSaves:saves,maxPasses:passes,maxRating:rs}))max(m,key,value,g);
 days.add(/^\d{4}-\d{2}-\d{2}$/.test(g.played_at)?g.played_at:new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid'}).format(new Date(g.played_at)));set(m,'activeDays',days.size);
}
export function buildMembers(archive:unknown,career:RawPlayer[],season:RawPlayer[]):Member[]{
 const members=new Map<string,Member>(),activeDays=new Map<string,Set<string>>();
 const get=(name:string)=>{const key=identity(name);let p=members.get(key);if(!p){p={key,name,archive:{},career:{},season:{},games:0};members.set(key,p);}return p;};
 for(const game of normalizeArchive(archive)){for(const p of ownPlayers(game)){const name=playerName(p);if(!name)continue;const member=get(name);const days=activeDays.get(member.key)||new Set<string>();activeDays.set(member.key,days);addGame(member.archive,p,game,days);member.games++;}}
 for(const [scope,rows] of [['career',career],['season',season]] as const)for(const p of rows){if(!p||typeof p!=='object')continue;const name=cleanName(p);if(name){const member=get(name);member[scope]=aggregate(p);member.name=name;}}
 return [...members.values()];
}
export function evaluate(m:Metrics,scope:Scope):Achievement[]{return definitionsFor(scope).map(def=>{const e=m[def.metric],earned=!!e&&e.value>=def.target;return {...def,value:e?.value??null,earned,xp:earned?points[def.rarity]:0,date:earned?e?.date:undefined,opponent:earned?e?.opponent:undefined};});}
export function memberScore(member:Member,scope:Scope){const earned=evaluate(member[scope],scope).filter(a=>a.earned);return {earned:earned.length,xp:earned.reduce((sum,a)=>sum+a.xp,0)};}
export function rankMembers(members:Member[],scope:Scope){return members.map(member=>({member,...memberScore(member,scope)})).filter(row=>Object.keys(row.member[scope]).length>0).sort((a,b)=>b.xp-a.xp||b.earned-a.earned||a.member.name.localeCompare(b.member.name,'es'));}
