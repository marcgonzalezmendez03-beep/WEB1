import * as T from 'three';
export function createBroadcast3D(){
 const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(1920,1080,false);renderer.setClearColor(0x090b14);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.18;renderer.outputColorSpace=T.SRGBColorSpace;
 const scene=new T.Scene();scene.fog=new T.FogExp2(0x090b14,.012);
 const camera=new T.PerspectiveCamera(43,16/9,.1,250);
 scene.add(new T.HemisphereLight(0xbddcff,0x34202c,2.1));
 const key=new T.DirectionalLight(0xffffff,3);key.position.set(-20,40,18);key.castShadow=true;key.shadow.mapSize.set(2048,2048);key.shadow.bias=-.0002;key.shadow.normalBias=.035;key.shadow.camera.left=-42;key.shadow.camera.right=42;key.shadow.camera.top=42;key.shadow.camera.bottom=-42;scene.add(key);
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
 const fabric=document.createElement('canvas');fabric.width=512;fabric.height=512;const fg=fabric.getContext('2d')!;fg.fillStyle='#dedede';fg.fillRect(0,0,512,512);for(let y=0;y<512;y+=4){fg.fillStyle=y%8?'#d2d2d2':'#eeeeee';fg.fillRect(0,y,512,1)}for(let x=0;x<512;x+=4){fg.fillStyle='#ffffff22';fg.fillRect(x,0,1,512)}const weave=new T.CanvasTexture(fabric);weave.wrapS=weave.wrapT=T.RepeatWrapping;weave.repeat.set(3,3);
 const kit=new T.MeshStandardMaterial({color:0xe92447,roughness:.72,bumpMap:weave,bumpScale:.035});const trim=mat(0x11131a);const gold=new T.MeshStandardMaterial({color:0xe7c779,metalness:.65,roughness:.28});
 const people:T.Group[]=[];const labels:T.Sprite[]=[];const rings:T.Mesh[]=[];const numbers:T.Mesh<T.PlaneGeometry,T.MeshBasicMaterial>[]=[];
 const outline=new T.Shape();outline.moveTo(-.34,1.22);outline.bezierCurveTo(-.58,1.2,-.75,1.04,-1.02,.92);outline.lineTo(-1.43,.47);outline.quadraticCurveTo(-1.46,.39,-1.36,.32);outline.lineTo(-.94,.04);outline.lineTo(-.72,.34);outline.bezierCurveTo(-.64,-.25,-.72,-.8,-.7,-1.17);outline.quadraticCurveTo(0,-1.28,.7,-1.17);outline.bezierCurveTo(.72,-.8,.64,-.25,.72,.34);outline.lineTo(.94,.04);outline.lineTo(1.36,.32);outline.quadraticCurveTo(1.46,.39,1.43,.47);outline.lineTo(1.02,.92);outline.bezierCurveTo(.75,1.04,.58,1.2,.34,1.22);outline.quadraticCurveTo(0,.78,-.34,1.22);
 const jerseyGeo=new T.ExtrudeGeometry(outline,{depth:.30,bevelEnabled:true,bevelThickness:.14,bevelSize:.10,bevelSegments:5,curveSegments:24,steps:2});jerseyGeo.translate(0,0,-.15);jerseyGeo.computeVertexNormals();
 for(let i=0;i<11;i++){const p=new T.Group();scene.add(p);people.push(p);const shirt=new T.Mesh(jerseyGeo,kit);shirt.position.y=2.45;shirt.castShadow=true;p.add(shirt);
 const collarCurve=new T.CatmullRomCurve3([new T.Vector3(-.34,3.69,.25),new T.Vector3(-.19,3.48,.29),new T.Vector3(0,3.43,.30),new T.Vector3(.19,3.48,.29),new T.Vector3(.34,3.69,.25)]);p.add(new T.Mesh(new T.TubeGeometry(collarCurve,24,.065,8,false),trim));
 for(const sign of [-1,1]){const cuff=new T.Mesh(new T.CapsuleGeometry(.075,.43,4,8),trim);cuff.position.set(sign*1.17,2.77,.16);cuff.rotation.z=sign*.95;p.add(cuff)}
 const crest=new T.Mesh(new T.CircleGeometry(.12,24),gold);crest.position.set(.39,2.98,.31);p.add(crest);
 const number=new T.Mesh(new T.PlaneGeometry(1.1,1.1),new T.MeshBasicMaterial({transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-2}));number.position.set(0,2.35,.32);p.add(number);numbers.push(number);
 const ring=new T.Mesh(new T.RingGeometry(1.05,1.16,80),new T.MeshBasicMaterial({color:0xff3158,side:T.DoubleSide}));ring.rotation.x=-Math.PI/2;ring.position.y=.06;p.add(ring);rings.push(ring);
 const pedestal=new T.Mesh(new T.CylinderGeometry(1.02,1.15,.16,64),new T.MeshStandardMaterial({color:0x151925,metalness:.7,roughness:.25}));pedestal.position.y=.09;p.add(pedestal);
 const sprite=new T.Sprite(new T.SpriteMaterial({depthTest:false,transparent:true}));sprite.position.set(0,4.3,0);sprite.scale.set(5.3,1.325,1);p.add(sprite);labels.push(sprite)}
 let signature='';
 function render(t:number,rows:number[],slots:string[],players:string[][],color:string,highlight:string){
 kit.color.set(color);const sig=JSON.stringify([slots,players]);if(sig!==signature){signature=sig;labels.forEach((sprite,i)=>{const p=players.find(p=>p[2]===slots[i]);const c=document.createElement('canvas');c.width=512;c.height=128;const g=c.getContext('2d')!;g.fillStyle='#10131de8';g.fillRect(0,0,512,128);g.fillStyle='#fff';g.textAlign='center';g.font='bold 44px Arial';g.fillText(p?('#'+p[2]+' '+p[0]):'POR CONFIRMAR',256,80,480);sprite.material.map?.dispose();sprite.material.map=new T.CanvasTexture(c);sprite.material.needsUpdate=true;const nc=document.createElement('canvas');nc.width=256;nc.height=256;const ng=nc.getContext('2d')!;ng.font='900 160px Arial';ng.textAlign='center';ng.strokeStyle='#10131a';ng.lineWidth=7;ng.strokeText(p?.[2]||'—',128,180);ng.fillStyle='#ffffff';ng.fillText(p?.[2]||'—',128,180);numbers[i].material.map?.dispose();numbers[i].material.map=new T.CanvasTexture(nc);numbers[i].material.needsUpdate=true})}
 let index=0;rows.forEach((count,row)=>{for(let j=0;j<count;j++){const i=index++;const p=people[i];p.position.set(((j+.5)/count-.5)*32,0,23-row*46/(rows.length-1));const v=Math.max(0,Math.min(1,(t-5-i*.32)*3));const a=1-Math.pow(1-v,3);p.visible=t>=5&&a>0;p.scale.setScalar(Math.max(.01,a));p.rotation.y=Math.atan2(camera.position.x-p.position.x,camera.position.z-p.position.z)+Math.sin(t*.7+i)*.09;rings[i].scale.setScalar(1+.12*Math.sin(t*4+i));}});
 if(t<5){camera.position.set(36*Math.cos(t*.1),24,43*Math.sin(t*.1)+30);camera.lookAt(0,0,0)}else if(t<14){const u=(t-5)/9;const q=u*u*(3-2*u);camera.position.set(10*Math.cos(q*Math.PI),42-8*q,52-8*q);camera.lookAt(0,0,0)}else{const i=slots.indexOf(highlight);const p=i>=0&&highlight?people[i]:null;if(p){camera.position.set(p.position.x+5,4.5,p.position.z+9);camera.lookAt(p.position.x,2,p.position.z)}else{camera.position.set(28,18,37);camera.lookAt(0,0,0)}}
 renderer.render(scene,camera);return renderer.domElement;
 }
 function dispose(){scene.traverse(o=>{if(o instanceof T.Mesh){o.geometry.dispose();const ms=Array.isArray(o.material)?o.material:[o.material];ms.forEach(m=>{if(m instanceof T.MeshBasicMaterial)m.map?.dispose();m.dispose()})}if(o instanceof T.Sprite){o.material.map?.dispose();o.material.dispose()}});weave.dispose();renderer.dispose();renderer.forceContextLoss()}
 return {render,dispose};
}
