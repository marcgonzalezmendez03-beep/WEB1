export type StudioFormat='wide'|'vertical'|'square';
export type StudioQuality=720|1080|1440|2160;
export type StudioFps=24|30|60;
export type StudioSet='locker'|'tunnel'|'stadium';
export const KIT_NAMES=['Primera equipación','Segunda equipación','Tercera equipación'] as const;
export const SET_NAMES:Record<StudioSet,string>={locker:'Vestuario',tunnel:'Túnel cinematográfico',stadium:'Estadio nocturno'};
export function exportSize(format:StudioFormat,quality:StudioQuality){
 const long=Math.round(quality*16/9/2)*2;
 return format==='vertical'?{width:quality,height:long}:format==='square'?{width:quality,height:quality}:{width:long,height:quality};
}
export function shotAt(t:number,duration:number){
 const total=Math.max(1,duration),time=Math.max(0,Math.min(total-.000001,t)),shot=Math.min(3,Math.floor(time/(total/4)));
 return {shot,progress:(time-shot*total/4)/(total/4),time};
}
export function targetBitrate(quality:StudioQuality,fps:StudioFps){
 return Math.round(({720:9,1080:18,1440:28,2160:52}[quality]) * (fps===60?1.5:fps===24?.85:1)*1e6);
}
export function codecOrder(preference:'auto'|'webm'):('avc'|'vp9'|'vp8')[]{
 return preference==='auto'?['avc','vp9','vp8']:['vp9','vp8'];
}
