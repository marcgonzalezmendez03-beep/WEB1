import {paintPortrait} from './playerPortraits';
export type BroadcastStyle='elite'|'modern'|'classic'|'cinema'|'minimal';
type Data={portraits:Record<string,HTMLImageElement>;visual:BroadcastStyle;opacity:number;headline:string;t:number;opponent:string;league:string;time:string;formation:string;rows:string[][];slots:string[];players:string[][];color:string;highlight:string;stat:string;background:HTMLImageElement|null;photos:HTMLImageElement[];crest:HTMLImageElement|null;own?:string|number;rival?:string|number};
export function paintBroadcast(g:CanvasRenderingContext2D,d:Data){
 const W=1920,H=1080,t=d.t,featured=d.players.find(p=>p[2]===d.highlight&&d.slots.includes(p[2])),duration=featured?24:18;g.save();g.clearRect(0,0,W,H);g.imageSmoothingEnabled=true;g.imageSmoothingQuality='high';
 const themes={elite:{base:'#080b12',mid:'#1b1720',accent:d.color,font:'Arial',ink:'#ffffff'},modern:{base:'#08051b',mid:'#25105a',accent:'#55e9ff',font:'Arial Black, Arial',ink:'#ffffff'},classic:{base:'#30261b',mid:'#58432b',accent:'#e5c28a',font:'Georgia',ink:'#fff0d6'},cinema:{base:'#030405',mid:'#151719',accent:'#d6ae69',font:'Arial',ink:'#ffffff'},minimal:{base:'#e8e9eb',mid:'#ffffff',accent:'#28384d',font:'Arial',ink:'#17212c'}};const theme=themes[d.visual];const accent=theme.accent;
 const text=(s:string,x:number,y:number,n:number,color='#fff',align:CanvasTextAlign='left',max=1700,weight=800)=>{g.fillStyle=color==='#fff'||color==='#ffffff'?theme.ink:color;g.font=weight+' '+n+'px '+theme.font;g.textAlign=align;g.fillText(s,x,y,max)};
 const rect=(x:number,y:number,w:number,h:number,c:string)=>{g.fillStyle=c;g.fillRect(x,y,w,h)};
 const ease=(v:number)=>1-Math.pow(1-Math.max(0,Math.min(1,v)),3);
 const bg=g.createLinearGradient(0,0,W,H);bg.addColorStop(0,theme.base);bg.addColorStop(.55,theme.mid);bg.addColorStop(1,theme.base);rect(0,0,W,H,bg as unknown as string);
 const photo=d.background||d.photos[Math.min(d.photos.length-1,Math.floor(t/duration*d.photos.length))];if(photo){const im=photo,k=Math.max(W/im.width,H/im.height)*(1+t*.002);g.drawImage(im,(W-im.width*k)/2,(H-im.height*k)/2,im.width*k,im.height*k);rect(0,0,W,H,d.visual==='minimal'?'rgba(240,242,245,'+d.opacity/100+')':'rgba(8,11,19,'+d.opacity/100+')')}
 const light=g.createRadialGradient(1500,250,0,1500,250,1100);light.addColorStop(0,accent+'44');light.addColorStop(1,'#00000000');g.fillStyle=light;g.fillRect(0,0,W,H);
 if(d.visual==='classic'){g.strokeStyle=accent;g.lineWidth=3;g.strokeRect(45,45,1830,990);g.strokeRect(55,55,1810,970)}else if(d.visual==='cinema'){rect(0,0,W,55,'#000');rect(0,1025,W,55,'#000')}else if(d.visual==='minimal'){rect(0,0,18,H,accent);rect(76,155,1768,2,'#17212c33')}else if(d.visual==='modern'){g.save();g.translate(1450+Math.sin(t*2)*50,0);g.rotate(-.5);rect(0,-400,220,1900,'#6d28d944');rect(240,-400,12,1900,accent);g.restore()}
 g.save();g.translate(1450,0);g.rotate(-.27);for(let i=0;i<9;i++)rect(i*65-220,-400,2,1900,'#ffffff0d');rect(180,-400,90,1900,accent+'18');g.restore();
 rect(76,72,48,8,accent);if(d.crest){g.drawImage(d.crest,76,88,78,72)}text('LOS INTOCABLES FC',d.crest?170:76,123,30,'#fff');text(d.league.toUpperCase(),1844,123,27,'#c7c9d2','right',900,600);
 const shirt=(x:number,y:number,size:number,num:string)=>{const im=d.portraits[num];if(im){paintPortrait(g,im,x,y,size*.85,size*1.15);return}g.save();g.translate(x,y);g.scale(size/180,size/180);const p=new Path2D('M -28 -75 Q -45 -75 -65 -61 L -99 -35 Q -105 -28 -97 -20 L -69 1 L -52 -19 L -49 72 Q 0 84 49 72 L 52 -19 L 69 1 L 97 -20 Q 105 -28 99 -35 L 65 -61 Q 45 -75 28 -75 Q 0 -43 -28 -75 Z');g.shadowColor='#000b';g.shadowBlur=22;g.shadowOffsetY=12;g.fillStyle=d.visual==='classic'?'#6c4a2d':d.visual==='minimal'?'#25364a':d.color;g.fill(p);g.shadowColor='transparent';g.save();g.clip(p);rect(-19,-90,38,180,'#111722');const shade=g.createLinearGradient(-100,-60,100,80);shade.addColorStop(0,'#ffffff55');shade.addColorStop(.45,'#ffffff00');shade.addColorStop(1,'#00000088');g.fillStyle=shade;g.fillRect(-110,-90,220,180);for(let i=-100;i<100;i+=3)rect(i,-85,1,170,'#ffffff08');g.restore();g.strokeStyle='#ffffff40';g.lineWidth=1.5;g.stroke(p);g.strokeStyle='#10141d';g.lineWidth=8;g.beginPath();g.moveTo(-28,-75);g.quadraticCurveTo(0,-43,28,-75);g.stroke();text(num,0,25,55,'#fff','center',100);g.restore()};
 if(t<4){const a=ease(t*2);g.save();g.translate(0,(1-a)*40);g.globalAlpha=a;text(d.headline.toUpperCase()||'MATCHDAY',76,345,d.visual==='classic'?118:144,'#fff','left',1400);if(d.crest){g.drawImage(d.crest,1530,150,290,266)}rect(80,382,1760,3,'#ffffff33');text('LOS INTOCABLES',80,535,86,'#fff','left',820);text('VS',960,535,55,accent,'center');text(d.opponent.toUpperCase()||'RIVAL POR CONFIRMAR',1840,535,86,'#fff','right',820);text(d.time+' H',80,790,150,'#fff');text('PREVIA OFICIAL',84,850,28,'#b9bdc8');g.restore()}
 else if(t<13){const groups=d.rows.slice().reverse();let index=0;const section=Math.min(groups.length-1,Math.floor((t-4)/9*groups.length));const offset=groups.slice(0,section).reduce((n,r)=>n+r.length,0);const row=groups[section];const title=section===0?'PORTERÍA':section===1?'DEFENSA':section===groups.length-1?'ATAQUE':'CENTRO DEL CAMPO';text(title,76,275,100);text(d.formation,1844,270,48,accent,'right');rect(76,310,1768,3,'#ffffff30');row.forEach((role,j)=>{const i=offset+j,p=d.players.find(p=>p[2]===d.slots[i]);const x=76+(j+.5)*1768/row.length;const size=Math.min(320,1350/row.length);const a=ease(((t-4)/9*groups.length-section)*4-j*.12);g.save();g.globalAlpha=a;shirt(x,555+(1-a)*35,size,p?.[2]||'—');text(role,x,770,30,accent,'center');text(p?.[0]||'POR CONFIRMAR',x,830,44,'#fff','center',1650/row.length);g.restore()});groups.forEach((r,j)=>{rect(76+j*1768/groups.length,930,1768/groups.length-8,5,j<=section?accent:'#ffffff22');index+=r.length});void index}
 else {
 const rows=d.rows.slice().reverse(),px=760,py=300,pw=1060,ph=680;
 const points=rows.flatMap((r,k)=>r.map((role,j)=>({role,x:px+(j+.5)*pw/r.length,y:py+ph-65-k*(ph-130)/Math.max(1,rows.length-1),max:pw/r.length-12})));
 const target=featured?points[d.slots.indexOf(featured[2])]:undefined;
 const zoom=target?ease((t-16)/2.4):0,fade=1-zoom;
 g.save();g.globalAlpha=fade;
 text('ONCE TITULAR',76,240,92);text(d.formation,1844,240,52,accent,'right');
 rect(px,py,pw,ph,'#ffffff08');g.strokeStyle='#ffffff30';g.lineWidth=2;g.strokeRect(px,py,pw,ph);g.beginPath();g.moveTo(px,py+ph/2);g.lineTo(px+pw,py+ph/2);g.stroke();
 points.forEach((point,i)=>{const p=d.players.find(p=>p[2]===d.slots[i]);if(target===point&&zoom>0)return;shirt(point.x,point.y-12,Math.min(85,410/rows.length),p?.[2]||'—');text(p?.[0]||point.role,point.x,point.y+43,23,'#fff','center',point.max)});
 d.slots.forEach((slot,j)=>{const p=d.players.find(p=>p[2]===slot);const y=315+j*57;text(p?.[2]||'—',76,y,30,accent);text(p?.[0]||'POR CONFIRMAR',160,y,30,'#fff','left',530);rect(76,y+14,600,1,'#ffffff18')});g.restore();
 if(target&&featured&&zoom>0){
 const x=target.x+(510-target.x)*zoom,y=target.y-12+(540-(target.y-12))*zoom;
 const size=Math.min(85,410/rows.length)+(520-Math.min(85,410/rows.length))*zoom;
 g.save();g.globalAlpha=zoom;const halo=g.createRadialGradient(x,y,20,x,y,460);halo.addColorStop(0,accent+'55');halo.addColorStop(1,'#00000000');g.fillStyle=halo;g.fillRect(0,0,W,H);g.restore();
 shirt(x,y,size,featured[2]);
 const panel=ease((t-17.2)/1.4);g.save();g.globalAlpha=panel;g.translate((1-panel)*100,0);
 rect(950,300,8,480,accent);text('JUGADOR DESTACADO',990,355,36,accent);text(featured[0].toUpperCase(),990,500,108,'#fff','left',820);text('#'+featured[2]+'  /  '+target.role,990,585,54,accent);rect(990,620,790,2,'#ffffff40');
 const words=d.stat.trim().split(/\s+/),lines:string[]=[];let line='';g.font='800 52px '+theme.font;for(const word of words){const next=line?line+' '+word:word;if(line&&g.measureText(next).width>790){lines.push(line);line=word}else line=next}if(line)lines.push(line);lines.slice(0,4).forEach((l,i)=>text(l,990,700+i*62,52,'#fff','left',790));g.restore();
 }
 }

 rect(76,1010,1768,3,'#ffffff22');rect(76,1010,1768*t/duration,3,accent);text('LOS INTOCABLES  /  MATCH PRESENTATION',76,1050,18,'#9ca0ad');g.restore();
}
