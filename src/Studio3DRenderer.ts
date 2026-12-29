import * as T from 'three';
import {KIT_NAMES,shotAt,type StudioFormat,type StudioSet} from './studio3DSettings';
export const STUDIO_ASSETS={reference:'/studio/kits-reference.webp',crest:'/studio/crest-2025.webp'};
export type StudioSource={name:string;dorsal:string;portrait:HTMLImageElement|null;kit:number;set:StudioSet};
export type StudioVisual={shots:StudioSource[];kits:HTMLCanvasElement[];crest:HTMLCanvasElement;headline:string;tagline:string;duration:number;format:StudioFormat;accent:string};
const clamp=(v:number,a=0,b=1)=>Math.min(b,Math.max(a,v));
const ease=(t:number)=>1-Math.pow(1-clamp(t),3);
const polys=[
 [[162,691],[168,663],[173,649],[183,641],[200,632],[211,629],[223,631],[237,633],[243,631],[254,636],[266,643],[273,655],[279,689],[263,696],[254,694],[257,727],[261,769],[246,774],[222,776],[196,774],[181,770],[184,731],[187,696],[179,697]],
 [[369,690],[375,662],[381,650],[396,641],[413,632],[427,630],[443,634],[459,639],[474,650],[481,674],[485,690],[472,696],[465,691],[466,720],[472,770],[454,774],[424,776],[399,774],[386,771],[389,734],[392,696],[384,695]],
 [[577,690],[582,666],[587,652],[603,640],[615,633],[627,628],[639,629],[648,633],[662,636],[678,647],[685,664],[692,690],[680,695],[669,692],[670,720],[676,770],[656,774],[634,775],[611,774],[593,769],[597,720],[598,694],[589,696]]
];
const bounds=[[160,624,122,154],[367,626,121,153],[575,625,120,154]];
const crestOutline=[[627,43],[707,61],[746,87],[763,157],[826,181],[843,212],[877,209],[928,204],[973,223],[1000,292],[1048,318],[1058,344],[1036,368],[1015,377],[1026,421],[1084,457],[1088,484],[1120,525],[1134,593],[1136,820],[1076,860],[1040,851],[1005,835],[972,914],[926,968],[859,1034],[785,1090],[702,1150],[627,1199],[552,1153],[469,1097],[395,1035],[320,963],[274,900],[243,837],[191,858],[124,823],[124,591],[134,540],[165,514],[194,480],[194,459],[237,421],[249,381],[199,355],[191,331],[212,309],[259,286],[270,247],[308,215],[361,211],[400,221],[427,211],[416,190],[454,167],[507,154],[524,79],[565,58]];
export function loadStudioImage(url:string){return new Promise<HTMLImageElement>((resolve,reject)=>{const im=new Image();im.onload=()=>resolve(im);im.onerror=()=>reject(Error('No se pudo cargar la imagen'));im.src=url})}
const canvas=(w:number,h:number)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c};
function g2(c:HTMLCanvasElement){const g=c.getContext('2d');if(!g)throw Error('Canvas 2D no disponible');return g}
export function exactKit(im:HTMLImageElement,index:number){
 const [x,y,w,h]=bounds[index],c=canvas(720,Math.round(720*h/w)),g=g2(c),sx=c.width/w,sy=c.height/h;
 g.beginPath();polys[index].forEach(([px,py],i)=>i?g.lineTo((px-x)*sx,(py-y)*sy):g.moveTo((px-x)*sx,(py-y)*sy));g.closePath();g.clip();g.imageSmoothingQuality='high';g.drawImage(im,x,y,w,h,0,0,c.width,c.height);return c;
}
export function exactCrest(im:HTMLImageElement){
 const c=canvas(1254,1254),g=g2(c);g.beginPath();crestOutline.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();g.clip();g.drawImage(im,0,0,1254,1254);return c;
}
export function uploadedArt(im:HTMLImageElement,max=2048){
 const scale=Math.min(1,max/Math.max(im.naturalWidth,im.naturalHeight)),c=canvas(Math.max(1,Math.round(im.naturalWidth*scale)),Math.max(1,Math.round(im.naturalHeight*scale)));g2(c).drawImage(im,0,0,c.width,c.height);return c;
}
function cover(g:CanvasRenderingContext2D,im:CanvasImageSource,iw:number,ih:number,x:number,y:number,w:number,h:number){
 const k=Math.max(w/iw,h/ih),nw=iw*k,nh=ih*k;g.save();g.beginPath();g.rect(x,y,w,h);g.clip();g.drawImage(im,x+(w-nw)/2,y+(h-nh)/2,nw,nh);g.restore();
}
function portraitCard(im:HTMLImageElement|null,name:string){
 const c=canvas(1024,1536),g=g2(c);g.fillStyle='#11131e';g.fillRect(0,0,1024,1536);
 if(im)cover(g,im,im.naturalWidth,im.naturalHeight,0,0,1024,1536);
 else {const bg=g.createLinearGradient(0,0,1024,1536);bg.addColorStop(0,'#172a43');bg.addColorStop(1,'#080b12');g.fillStyle=bg;g.fillRect(0,0,1024,1536);g.fillStyle='#d3b768';g.font='800 180px Arial';g.textAlign='center';g.fillText(name.slice(0,2).toUpperCase(),512,820);}
 const shade=g.createLinearGradient(0,1000,0,1536);shade.addColorStop(0,'#070a1000');shade.addColorStop(1,'#070a10');g.fillStyle=shade;g.fillRect(0,1000,1024,536);
 return c;
}
const material=(color:number,metalness=.1,roughness=.45)=>new T.MeshStandardMaterial({color,metalness,roughness});
const emissive=(color:number)=>new T.MeshBasicMaterial({color,toneMapped:false});
const box=(group:T.Object3D,w:number,h:number,d:number,x:number,y:number,z:number,mat:T.Material)=>{const m=new T.Mesh(new T.BoxGeometry(w,h,d),mat);m.position.set(x,y,z);m.castShadow=true;m.receiveShadow=true;group.add(m);return m};
function texture(im:HTMLCanvasElement,anisotropy:number){const t=new T.CanvasTexture(im);t.colorSpace=T.SRGBColorSpace;t.anisotropy=anisotropy;t.minFilter=T.LinearMipmapLinearFilter;t.magFilter=T.LinearFilter;return t}
function dispose(obj:T.Object3D){const mats=new Set<T.Material>(),geos=new Set<T.BufferGeometry>(),texs=new Set<T.Texture>();obj.traverse(o=>{if(o instanceof T.Mesh){geos.add(o.geometry);(Array.isArray(o.material)?o.material:[o.material]).forEach(m=>{mats.add(m);for(const v of Object.values(m))if(v instanceof T.Texture)texs.add(v)})}});geos.forEach(g=>g.dispose());mats.forEach(m=>m.dispose());texs.forEach(t=>t.dispose());}
function cloth(image:HTMLCanvasElement,anisotropy:number){
 const a=image.width/image.height,w=1.86,h=w/a,geo=new T.PlaneGeometry(w,h,54,54),p=geo.attributes.position;
 for(let i=0;i<p.count;i++){const x=p.getX(i),y=p.getY(i),nx=x/(w/2);p.setZ(i,.14*(1-nx*nx)+.018*Math.cos(x*13+y*3)+.012*Math.sin(y*12+x*6));}
 p.needsUpdate=true;geo.computeVertexNormals();
 const tex=texture(image,anisotropy);
 // Diffuse source artwork, small amount of real PBR light, no invented back design.
 const m=new T.MeshPhysicalMaterial({map:tex,emissiveMap:tex,emissive:0xffffff,emissiveIntensity:.42,roughness:.71,metalness:0,clearcoat:.06,clearcoatRoughness:.65,transparent:true,alphaTest:.12,side:T.DoubleSide});
 const o=new T.Mesh(geo,m);o.castShadow=true;return o;
}
function portraitMesh(im:HTMLCanvasElement,anisotropy:number){
 const group=new T.Group(),map=texture(im,anisotropy);
 const frame=box(group,2.1,3.15,.095,0,0,-.045,material(0x1d2535,.7,.27));frame.castShadow=false;
 const art=new T.Mesh(new T.PlaneGeometry(2.02,3.04),new T.MeshBasicMaterial({map,toneMapped:false}));art.position.z=.013;group.add(art);
 return group;
}
function logoMesh(im:HTMLCanvasElement,anisotropy:number){
 const map=texture(im,anisotropy);return new T.Mesh(new T.PlaneGeometry(1.58,1.58),new T.MeshBasicMaterial({map,transparent:true,alphaTest:.08,toneMapped:false,side:T.DoubleSide}));
}
function buildSet(kind:StudioSet){
 const group=new T.Group();const base=material(0x101827,.45,.32),metal=material(0x263244,.65,.25),gold=material(0xc69b48,.65,.26),neon=emissive(kind==='locker'?0x7dc7ff:kind==='tunnel'?0xffc66c:0xbce9ff);
 box(group,28,.15,18,0,-.12,-4,base);box(group,28,8,.35,0,3.3,-4.8,base);
 if(kind==='locker'){
  for(let i=-5;i<=5;i++){const x=i*1.52;box(group,1.43,4.7,.26,x,2.4,-4.45,metal);box(group,1.28,4.5,.15,x,2.4,-4.24,base);box(group,1.15,.055,.05,x,4.46,-4.12,neon);box(group,.07,4.6,.09,x-.7,2.4,-4.1,gold);for(let n=0;n<3;n++)box(group,.48,.035,.045,x,.55+n*.12,-4.1,metal);}
  box(group,18,.18,.6,0,.62,-3.65,metal);
 }else if(kind==='tunnel'){
  for(let i=0;i<8;i++){const z=-5+i*.62;for(const sign of [-1,1]){box(group,.2,5,.23,sign*4.6,2.5,z,metal);box(group,.07,4.3,.05,sign*4.45,2.5,z,neon);}box(group,9.3,.14,.12,0,4.93,z,metal);box(group,6,.035,.035,0,4.81,z,neon);}
  for(const sign of [-1,1])box(group,.045,.02,11,sign*3.1,-.027,-1,neon);
 }else{
  const turf=[material(0x17312b,0,.89),material(0x23473a,0,.89)];
  for(let i=0;i<8;i++)box(group,20,.025,1.5,0,-.028,i*1.5-6,turf[i%2]);
  for(let i=0;i<5;i++){box(group,20,.3,.4,0,i*.45+.3,-4.4-i*.38,metal);for(let j=-15;j<=15;j++)box(group,.33,.23,.08,j*.58,i*.45+.41,-4.17-i*.38,base);}
  for(const x of [-5,5]){box(group,.16,5.6,.16,x,2.8,-3.8,metal);for(let i=0;i<4;i++)for(let j=0;j<2;j++)box(group,.52,.36,.15,x+(i-1.5)*.51,5.05+j*.36,-3.7,neon);}
 }
 return group;
}
type WorldAssets={portraits:T.Group[];kits:T.Mesh[];finalKits:T.Mesh[];crest:T.Mesh;root:T.Group};
export class Studio3DRenderer{
 private output:HTMLCanvasElement;private ctx:CanvasRenderingContext2D;private renderer:T.WebGLRenderer;private scene:T.Scene;private camera:T.PerspectiveCamera;private world:WorldAssets|null=null;private stages:Record<StudioSet,T.Group>;private key:T.DirectionalLight;private rim:T.PointLight;private fill:T.PointLight;private config:StudioVisual|null=null;private disposed=false;private width=960;private height=540;
 constructor(output:HTMLCanvasElement){
  this.output=output;this.ctx=g2(output);this.renderer=new T.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:true,powerPreference:'high-performance'});
  this.renderer.outputColorSpace=T.SRGBColorSpace;this.renderer.toneMapping=T.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.15;this.renderer.shadowMap.enabled=true;this.renderer.shadowMap.type=T.PCFSoftShadowMap;
  this.scene=new T.Scene();this.scene.background=new T.Color(0x060b14);this.scene.fog=new T.FogExp2(0x060b14,.028);this.camera=new T.PerspectiveCamera(36,16/9,.1,65);
  this.scene.add(new T.HemisphereLight(0xc1dbff,0x26313b,1.45));
  this.key=new T.DirectionalLight(0xfff3de,3.4);this.key.position.set(-4,7,5);this.key.castShadow=true;this.key.shadow.mapSize.set(1024,1024);this.key.shadow.camera.left=-7;this.key.shadow.camera.right=7;this.key.shadow.camera.top=7;this.key.shadow.camera.bottom=-7;this.key.shadow.normalBias=.035;this.scene.add(this.key);
  this.rim=new T.PointLight(0x82bdff,56,16);this.rim.position.set(4,4,-1.7);this.scene.add(this.rim);this.fill=new T.PointLight(0xe4b055,30,13);this.fill.position.set(-3,2,4);this.scene.add(this.fill);
  this.stages={locker:buildSet('locker'),tunnel:buildSet('tunnel'),stadium:buildSet('stadium')};Object.values(this.stages).forEach(s=>this.scene.add(s));
  this.resize(960,540);
 }
 resize(w:number,h:number){if(this.disposed)return;const limit=this.renderer.capabilities.maxTextureSize;if(w>limit||h>limit)throw Error('La GPU no admite esa resolución. Elige 1080p o 720p.');this.width=w;this.height=h;this.output.width=w;this.output.height=h;this.renderer.setPixelRatio(1);this.renderer.setSize(w,h,false);this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.key.shadow.mapSize.set(w>=2560?2048:1024,w>=2560?2048:1024);if(this.key.shadow.map){this.key.shadow.map.dispose();this.key.shadow.map=null;}}
 setVisual(config:StudioVisual){
  if(this.disposed)return;this.config=config;
  if(this.world){this.scene.remove(this.world.root);dispose(this.world.root);}
  const root=new T.Group(),a=Math.min(16,this.renderer.capabilities.getMaxAnisotropy()),portraits=config.shots.map(s=>portraitMesh(portraitCard(s.portrait,s.name),a)),kits=config.kits.map(im=>cloth(im,a)),finalKits=config.kits.map(im=>cloth(im,a)),crest=logoMesh(config.crest,a);
  [...portraits,...kits,...finalKits,crest].forEach(o=>root.add(o));this.scene.add(root);this.world={root,portraits,kits,finalKits,crest};
 }
 updateText(config:StudioVisual){this.config=config;}
 render(time:number){
  const c=this.config,w=this.world;if(!c||!w||this.disposed)return;
  const {shot,progress:p}=shotAt(time,c.duration),vertical=c.format==='vertical',square=c.format==='square',narrow=vertical||square,entry=ease(p*3.3),drift=Math.sin(p*Math.PI),selected=c.shots[Math.min(2,shot)];
  const set=shot===3?'tunnel':selected.set;Object.entries(this.stages).forEach(([k,g])=>g.visible=k===set);
  this.rim.color.set(shot===1?'#e35280':shot===2?'#e9b55b':'#5aaeff');this.fill.color.set(c.accent);
  [...w.portraits,...w.kits,...w.finalKits,w.crest].forEach(o=>o.visible=false);
  this.camera.position.set((narrow?0:-.14)+Math.sin(p*Math.PI)*.17,vertical?2.45:2.08,(vertical?11.2:square?9.8:8.45)-.32*p);
  this.camera.lookAt(0,vertical?2.25:1.88,0);
  if(shot<3){
   const portrait=w.portraits[shot],kit=w.kits[selected.kit];portrait.visible=true;kit.visible=true;
   portrait.position.set(narrow?-.52:1.65,vertical?2.95:2.33,-.53);portrait.scale.setScalar(vertical?.83:.97);portrait.rotation.set(0,narrow?.06:-.11,.018*Math.sin(p*4));
   kit.position.set((narrow?.77:2.32)+(1-entry)*.62,(vertical?1.91:1.58)-(1-entry)*.65,.72);kit.rotation.set(-.04,-.35+entry*.5+Math.sin(p*5)*.13,.08*(1-entry));kit.scale.setScalar((vertical?.82:.91)+.06*drift);
  }else{
   w.crest.visible=true;w.crest.position.set(0,vertical?4.63:3.58,.2);w.crest.scale.setScalar(vertical?.77:.82);w.crest.rotation.y=Math.sin(p*2)*.08;
   w.finalKits.forEach((kit,i)=>{kit.visible=true;kit.position.set((i-1)*(vertical?1.20:square?1.95:2.32),(vertical?2.91:1.83)+(i===1?.12:0)-(1-entry)*.12,.45-Math.abs(i-1)*.15);kit.scale.setScalar((vertical?.58:square?.84:.94)*(.90+.10*entry));kit.rotation.set(.01,(i-1)*-.14+(1-entry)*.35,Math.sin(p*4+i)*.025);});
  }
  this.renderer.render(this.scene,this.camera);this.ctx.drawImage(this.renderer.domElement,0,0,this.width,this.height);this.overlay(c,shot,p,entry);
 }
 private overlay(c:StudioVisual,shot:number,p:number,entry:number){
  const g=this.ctx,W=this.width,H=this.height,narrow=c.format!=='wide',vertical=c.format==='vertical',accent=c.accent;g.save();g.setTransform(1,0,0,1,0,0);
  const fit=(s:string,x:number,y:number,size:number,color:string,max:number,center=false,weight=800)=>{
   g.fillStyle=color;g.textAlign=center?'center':'left';g.font=weight+' '+Math.round(size)+'px "Barlow Condensed","Arial Narrow",Arial,sans-serif';g.fillText(s,x,y,max);
  };
  const top=g.createLinearGradient(0,0,0,H);top.addColorStop(0,'#05070acc');top.addColorStop(.24,'#05070a00');top.addColorStop(.7,'#05070a00');top.addColorStop(1,'#05070ae8');g.fillStyle=top;g.fillRect(0,0,W,H);
  if(shot!==3&&!narrow){
   const grad=g.createLinearGradient(0,0,W*.65,0);grad.addColorStop(0,'#060912ed');grad.addColorStop(.55,'#060912b0');grad.addColorStop(1,'#06091200');g.fillStyle=grad;g.fillRect(0,0,W,H);
  }
  const border=Math.max(12,W*.026);g.fillStyle=accent;g.fillRect(border,H*.075,Math.max(3,W*.004),H*.047);
  fit('LOS INTOCABLES FC',border+W*.017,H*.11,Math.min(W*.028,H*.048),'#ffffff',W*.82);
  if(shot<3){
   const s=c.shots[shot],label=KIT_NAMES[s.kit].toUpperCase(),x=narrow?W/2:W*.062;
   if(narrow){fit(s.name.toUpperCase(),x,H*(vertical?.19:.19),W*.094,'#fff',W*.87,true);fit(label,x,H*(vertical?.235:.245),W*.036,accent,W*.87,true);fit('2025  /  NUEVA EQUIPACIÓN',W/2,H*.94,W*.035,'#fff',W*.90,true,650);}
   else{
    g.globalAlpha=clamp(.64+entry*.36);fit('PRESENTACIÓN 2025',x,H*.36,H*.041,accent,W*.44,false,650);
    fit(s.name.toUpperCase(),x,H*.52,H*.13,'#fff',W*.43);fit(label,x,H*.61,H*.052,accent,W*.43);
    g.fillStyle=accent;g.fillRect(x,H*.66,W*.09,H*.005);
    fit('NUEVO ESCUDO · MISMA IDENTIDAD',x,H*.85,H*.035,'#e3e7ed',W*.52,false,650);
   }
  }else{
   const max=W*.91,headline=c.headline.toUpperCase();const lines=vertical&&headline.length>27?headline.split(/(?<=\.)\s+/):[headline];
   if(lines.length>1)lines.slice(0,2).forEach((line,i)=>fit(line,W/2,H*(.805+i*.053),W*.059,'#fff',max,true));else fit(headline,W/2,H*(vertical?.85:.86),Math.min(W*.063,H*.073),'#fff',max,true);
   fit(c.tagline.toUpperCase(),W/2,H*.933,Math.min(W*.035,H*.042),accent,max,true,700);
  }
  g.globalAlpha=1;
  // Fine motion accents and a brief, smooth launch cut.
  const flash=Math.max(0,1-p*18)*.065;g.fillStyle='rgba(255,235,195,'+flash+')';g.fillRect(0,0,W,H);g.restore();
 }
 destroy(){if(this.disposed)return;this.disposed=true;dispose(this.scene);this.renderer.dispose();this.renderer.forceContextLoss();}
}
