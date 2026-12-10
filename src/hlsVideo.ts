import Hls from 'hls.js';
export function attachVideo(v:HTMLVideoElement,url:string):()=>void{
 if(!url)return ()=>{};
 if(url.startsWith('/api/twitch/video/')&&Hls.isSupported()){
  const h=new Hls({maxBufferLength:15,maxMaxBufferLength:30,backBufferLength:10,maxBufferSize:32*1024*1024});
  h.on(Hls.Events.ERROR,(_,data)=>{if(data.fatal)v.dispatchEvent(new Event('error'))});
  h.loadSource(url);h.attachMedia(v);
  return ()=>h.destroy();
 }
 v.src=url;return ()=>{v.removeAttribute('src');v.load()};
}
