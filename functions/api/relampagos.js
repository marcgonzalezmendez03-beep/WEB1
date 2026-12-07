export async function onRequestGet({env}) {
 try {
  const origin=(env.MATCH_API_ORIGIN||"https://p01--los-intocables-fc--rms4yk6fyczc.code.run").replace(/\/$/,"");
  const r=await fetch(origin+"/api/relampagos",{signal:AbortSignal.timeout(20000),headers:{Accept:"application/json"}});
  if(!r.ok)throw Error("Backend unavailable");
  const data=await r.json();
  if(!Array.isArray(data.tournaments))throw Error("Invalid response");
  return Response.json(data,{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Torneos no disponibles"},{status:502});}
}
