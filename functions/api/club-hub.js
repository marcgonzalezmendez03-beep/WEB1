export async function onRequestGet({env}) {
 try {
  const origin=(env.MATCH_API_ORIGIN||"https://los-intocables.onrender.com").replace(/\/$/,"");
  const url=new URL(origin);
  if(url.protocol!=="https:"||url.username||url.password)throw Error("Invalid origin");
  const r=await fetch(url.origin+"/api/club-hub",{signal:AbortSignal.timeout(15000),headers:{Accept:"application/json"}});
  if(!r.ok)throw Error("Backend unavailable");
  const data=await r.json();
  if(!Array.isArray(data.matches)||!Array.isArray(data.competitions)||!data.news)throw Error("Invalid response");
  return Response.json(data,{headers:{"Cache-Control":"public,max-age=30"}});
 }catch{return Response.json({error:"Centro de datos no disponible"},{status:502});}
}
