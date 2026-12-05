import * as T from 'three';
export function createBroadcast3D(){
 const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(1920,1080,false);renderer.setClearColor(0x090b14);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.35;
 const scene=new T.Scene();scene.fog=new T.FogExp2(0x090b14,.012);
 const camera=new T.PerspectiveCamera(43,16/9,.1,250);
 scene.add(new T.HemisphereLight(0xbddcff,0x34202c,2.1));
 const key=new T.DirectionalLight(0xffffff,3);key.position.set(-20,40,18);key.castShadow=true;key.shadow.mapSize.set(1024,1024);key.shadow.camera.left=-42;key.shadow.camera.right=42;key.shadow.camera.top=42;key.shadow.camera.bottom=-42;scene.add(key);
 const rim=new T.PointLight(0xff1748,1800,90);rim.position.set(20,15,-25);scene.add(rim);
 const mat=(color:number)=>new T.MeshStandardMaterial({color,roughness:.65});
 const box=(parent:T.Object3D,w:number,h:number,d:number,x:number,y:number,z:number,m:T.Material)=>{const mesh=new T.Mesh(new T.BoxGeometry(w,h,d),m);mesh.position.set(x,y,z);mesh.castShadow=true;mesh.receiveShadow=true;parent.add(mesh);return mesh};
 const grass=[mat(0x164b35),mat(0x205d40)],white=mat(0xe1eee8),dark=mat(0x151925),seat=mat(0x591a30);
 for(let i=0;i<10;i++)box(scene,38,.12,6,0,-.08,-27+i*6,grass[i%2]);
 for(const x of [-19,19])box(scene,.12,.04,60,x,.02,0,white);
 for(const z of [-30,0,30])box(scene,38,.04,.12,0,.02,z,white);
 const circle=new T.Mesh(new T.RingGeometry(5.8,5.94,80),white);circle.rotation.x=-Math.PI/2;circle.position.y=.04;scene.add(circle);
 for(const z of [-30,30]){const sign=Math.sign(z);for(const x of [-10,10])box(scene,.12,.04,10,x,.03,z-sign*5,white);box(scene,20,.04,.12,0,.03,z-sign*10,white);for(const x of [-3.6,3.6])box(scene,.13,2.5,.13,x,1.25,z,white);box(scene,7.3,.13,.13,0,2.5,z,white)}
 for(let i=0;i<6;i++){for(const sign of [-1,1]){box(scene,2.2,1+i*.7,76,sign*(23+i*2.2),(.5+i*.35),0,i%2?seat:dark);box(scene,46,1+i*.7,2.2,0,.5+i*.35,sign*(34+i*2.2),i%2?seat:dark)}}
 const glow=new T.MeshBasicMaterial({color:0xffe6ed});for(const x of [-25,25])for(const z of [-34,34]){box(scene,.55,17,.55,x,8.5,z,dark);box(scene,5,1.5,.6,x,17,z,glow)}
 const kit=new T.MeshStandardMaterial({color:0xe92447,roughness:.42,metalness:.08});const shorts=mat(0x11131a),skin=mat(0xb98062),boots=mat(0xe6e9ed);
 const people:T.Group[]=[];const labels:T.Sprite[]=[];const rings:T.Mesh[]=[];
 function capsule(parent:T.Object3D,r:number,len:number,x:number,y:number,z:number,m:T.Material,angle=0){const mesh=new T.Mesh(new T.CapsuleGeometry(r,len,4,8),m);mesh.position.set(x,y,z);mesh.rotation.z=angle;mesh.castShadow=true;parent.add(mesh);return mesh}
 for(let i=0;i<11;i++){const p=new T.Group();scene.add(p);people.push(p);const torso=new T.Mesh(new T.CylinderGeometry(.65,.47,1.35,12),kit);torso.position.y=2.65;torso.castShadow=true;p.add(torso);capsule(p,.36,.25,0,3.65,0,skin);capsule(p,.25,.5,0,1.72,0,shorts);for(const sign of [-1,1]){capsule(p,.22,.45,sign*.77,2.88,0,kit,sign*.4);capsule(p,.15,.65,sign*.98,2.25,0,skin,sign*.12);capsule(p,.24,.55,sign*.31,1.25,0,shorts);capsule(p,.18,.65,sign*.31,.53,0,kit);box(p,.4,.24,.65,sign*.31,.13,.15,boots)}
 const ring=new T.Mesh(new T.RingGeometry(.95,1.09,48),new T.MeshBasicMaterial({color:0xff3158,side:T.DoubleSide}));ring.rotation.x=-Math.PI/2;ring.position.y=.06;p.add(ring);rings.push(ring);
 const sprite=new T.Sprite(new T.SpriteMaterial({depthTest:false,transparent:true}));sprite.position.set(0,4.7,0);sprite.scale.set(6,1.5,1);p.add(sprite);labels.push(sprite)}
 let signature='';
 function render(t:number,rows:number[],slots:string[],players:string[][],color:string,highlight:string){
 kit.color.set(color);const sig=JSON.stringify([slots,players]);if(sig!==signature){signature=sig;labels.forEach((sprite,i)=>{const p=players.find(p=>p[2]===slots[i]);const c=document.createElement('canvas');c.width=512;c.height=128;const g=c.getContext('2d')!;g.fillStyle='#10131de8';g.fillRect(0,0,512,128);g.fillStyle='#fff';g.textAlign='center';g.font='bold 44px Arial';g.fillText(p?('#'+p[2]+' '+p[0]):'POR CONFIRMAR',256,80,480);sprite.material.map?.dispose();sprite.material.map=new T.CanvasTexture(c);sprite.material.needsUpdate=true})}
 let index=0;rows.forEach((count,row)=>{for(let j=0;j<count;j++){const i=index++;const p=people[i];p.position.set(((j+.5)/count-.5)*32,0,23-row*46/(rows.length-1));const a=Math.max(0,Math.min(1,(t-5-i*.32)*3));p.visible=t>=5&&a>0;p.scale.setScalar(Math.max(.01,a));p.rotation.y=Math.sin(t*.7+i)*.12;rings[i].scale.setScalar(1+.12*Math.sin(t*4+i));}});
 if(t<5){camera.position.set(36*Math.cos(t*.1),24,43*Math.sin(t*.1)+30);camera.lookAt(0,0,0)}else if(t<14){const q=(t-5)/9;camera.position.set(10*Math.cos(q*Math.PI),42-8*q,52-8*q);camera.lookAt(0,0,0)}else{const i=slots.indexOf(highlight);const p=i>=0&&highlight?people[i]:null;if(p){camera.position.set(p.position.x+5,4.5,p.position.z+9);camera.lookAt(p.position.x,2,p.position.z)}else{camera.position.set(28,18,37);camera.lookAt(0,0,0)}}
 renderer.render(scene,camera);return renderer.domElement;
 }
 function dispose(){scene.traverse(o=>{if(o instanceof T.Mesh){o.geometry.dispose();const ms=Array.isArray(o.material)?o.material:[o.material];ms.forEach(m=>m.dispose())}if(o instanceof T.Sprite){o.material.map?.dispose();o.material.dispose()}});renderer.dispose();renderer.forceContextLoss()}
 return {render,dispose};
}
