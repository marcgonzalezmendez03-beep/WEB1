export async function onRequestGet({env}) {
 const url="https://los-intocables.onrender.com/api/matches/detailed";
 const r=await fetch(url,{headers:{"Cache-Control":"no-cache"},cf:{cacheTtl:0,cacheEverything:false}});
 if(!r.ok)return Response.json({error:"Backend HTTP "+r.status},{status:502});
 const d=await r.json();
 if(!Array.isArray(d.matches))return Response.json({error:"Invalid backend response"},{status:502});
 return Response.json(d,{headers:{"Cache-Control":"no-store, max-age=0","X-Match-Source":"render-live"}});
}