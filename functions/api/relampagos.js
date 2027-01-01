export async function onRequestGet({env}) {
 try {
  const origin=(env.MATCH_API_ORIGIN||"https://los-intocables.onrender.com").replace(/\/$/,"");
  const r=await fetch(origin+"/api/relampagos",{signal:AbortSignal.timeout(20000),headers:{Accept:"application/json"}});
  if(!r.ok)throw Error("Backend unavailable");
  const data=await r.json();
  if(!Array.isArray(data.tournaments))throw Error("Invalid response");
  return Response.json({...data,backend_origin:new URL(origin).origin},{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Torneos no disponibles"},{status:502});}
}
