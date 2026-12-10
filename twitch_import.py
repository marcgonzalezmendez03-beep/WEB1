import asyncio
import re
import tempfile
import time
import secrets
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

router = APIRouter(prefix="/api/twitch")
root = Path(tempfile.mkdtemp(prefix="vod-"))
jobs = {}
class ImportRequest(BaseModel):
    url: str

from urllib.parse import urlsplit, urljoin
from urllib.request import build_opener, HTTPRedirectHandler, Request
from fastapi.responses import Response
def trusted(url):
    p=urlsplit(url)
    return p.scheme=="https" and not p.username and not p.password and p.port in (None,443) and any(p.hostname and (p.hostname==d or p.hostname.endswith("."+d)) for d in ("twitch.tv","ttvnw.net","cloudfront.net"))
class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("CDN no permitido")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch_cdn(url, limit):
    if not trusted(url):
        raise ValueError("CDN no permitido")
    with build_opener(SafeRedirect()).open(Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=30) as r:
        data=r.read(limit+1)
        if len(data)>limit:
            raise ValueError("Segmento demasiado grande")
        return data
async def download_vod(key, vod):
    job=jobs[key]
    proc=None
    try:
        proc=await asyncio.create_subprocess_exec("yt-dlp","--no-playlist","-f","best","-g","https://www.twitch.tv/videos/"+vod,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        out,_=await asyncio.wait_for(proc.communicate(),90)
        source=out.decode().strip()
        if proc.returncode or not trusted(source):
            raise RuntimeError("No se pudo resolver el directo público")
        playlist=(await asyncio.to_thread(fetch_cdn,source,8*1024*1024)).decode()
        if "#EXTINF:" not in playlist or "#EXT-X-ENDLIST" not in playlist or "#EXT-X-KEY:" in playlist or "#EXT-X-MAP:" in playlist:
            raise RuntimeError("Formato HLS no compatible")
        segments=[]
        lines=[]
        for line in playlist.splitlines():
            if line and not line.startswith("#"):
                target=urljoin(source,line)
                if not trusted(target):
                    raise RuntimeError("CDN no permitido")
                lines.append(f"/api/twitch/segment/{key}/{len(segments)}")
                segments.append(target)
            else:
                lines.append(line)
        job.update(status="ready",source=source,segments=segments,playlist="\n".join(lines)+"\n")
    except Exception as exc:
        job.update(status="error",error=str(exc))
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
        job["finished"]=time.time()

@router.post("/import")
async def start_import(body: ImportRequest):
    match = re.fullmatch(r"https://(?:www\.)?twitch\.tv/videos/(\d{1,20})(?:\?[^#\s]*)?", body.url.strip())
    if not match:
        raise HTTPException(400, "Introduce un enlace de vídeo guardado de Twitch")
    for key, job in list(jobs.items()):
        if job.get("finished", time.time()) < time.time()-86400:
            for p in root.glob(key+"*"):
                p.unlink(missing_ok=True)
            del jobs[key]
    if any(j["status"] == "loading" for j in jobs.values()) :
        raise HTTPException(429, "Importador ocupado; inténtalo más tarde")
    key = secrets.token_hex(16)
    jobs[key] = {"status":"loading", "downloaded_bytes":0}
    asyncio.create_task(download_vod(key, match.group(1)))
    return {"id":key}

@router.get("/status/{key}")
async def status(key: str):
    if key not in jobs:
        raise HTTPException(404)
    return {k:v for k,v in jobs[key].items() if k not in ('source','segments','playlist')}

@router.get("/video/{key}")
async def video(key: str):
    if jobs.get(key, {}).get("status") != "ready":
        raise HTTPException(404)
    return Response(jobs[key]["playlist"],media_type="application/vnd.apple.mpegurl")

segment_limit=asyncio.Semaphore(8)
@router.get("/segment/{key}/{index}")
async def segment(key:str,index:int):
    job=jobs.get(key,{})
    segments=job.get("segments",[])
    if not 0<=index<len(segments):
        raise HTTPException(404)
    async with segment_limit:
        try:
            data=await asyncio.to_thread(fetch_cdn,segments[index],64*1024*1024)
        except Exception:
            raise HTTPException(502,"Segmento no disponible")
    return Response(data,media_type="video/mp2t",headers={"Cache-Control":"private, max-age=600"})

import math
from starlette.background import BackgroundTask
from pydantic import Field
class RenderRequest(BaseModel):
    start: float
    end: float
    quality: int = 1080
    vertical: bool = True
    focus: float = 50
    focus_y: float = 50
    zoom: float = 1
    points: list[list[float]] = Field(default_factory=list, max_length=100)

render_lock = asyncio.Lock()

@router.post("/render/{key}")
async def render_clip(key: str, body: RenderRequest):
    if jobs.get(key, {}).get("status") != "ready":
        raise HTTPException(404)
    if body.quality not in (720,1080,1440) or not all(math.isfinite(x) for x in (body.start,body.end,body.focus,body.focus_y,body.zoom)) or not 0 <= body.start < body.end <= body.start+120 or not 1 <= body.zoom <= 3:
        raise HTTPException(400,"Configuración inválida")
    if render_lock.locked():
        raise HTTPException(429,"Renderizador ocupado")
    q=body.quality
    w,h=(q,q*16//9) if body.vertical else (q*16//9,q)
    fx=max(0,min(1,body.focus/100))
    fy=max(0,min(1,body.focus_y/100))
    z=body.zoom
    cw=f"trunc(min(iw,ih*{w}/{h})/{z}/2)*2"
    ch=f"trunc(min(ih,iw*{h}/{w})/{z}/2)*2"
    x=f"(iw-ow)*{fx}"
    y=f"(ih-oh)*{fy}"
    pts=body.points
    if body.vertical and 1<len(pts)<=300 and all(len(p)==3 and all(math.isfinite(v) for v in p) for p in pts):
        pts=sorted(pts)
        def expr(axis, dim, out, offset):
            vals=[(max(0,p[0]-body.start),max(0,min(1,p[axis]))) for p in pts]
            e=str(vals[-1][1])
            for (a,u),(b,v) in reversed(list(zip(vals,vals[1:]))):
                if b>a:
                    e=f"if(lt(t,{b}),{u}+({v-u})*clip((t-{a})/{b-a},0,1),{e})"
            return f"clip(({e})*{dim}-{out}/2+{offset}*({dim}-{out}),0,{dim}-{out})"
        x=expr(1,"iw","ow",fx-.5)
        y=expr(2,"ih","oh",fy-.5)
    vf=f"crop=w='{cw}':h='{ch}':x='{x}':y='{y}',scale={w}:{h}:flags=lanczos,setsar=1"
    output=root/(secrets.token_hex(16)+".mp4")
    async with render_lock:
        proc=await asyncio.create_subprocess_exec("ffmpeg","-hide_banner","-loglevel","error","-ss",str(body.start),"-i",jobs[key]["source"],"-t",str(body.end-body.start),"-vf",vf,"-c:v","libx264","-preset","fast","-crf","17","-maxrate",str({720:8,1080:16,1440:28}[q])+"M","-bufsize",str({720:16,1080:32,1440:56}[q])+"M","-pix_fmt","yuv420p","-threads","2","-c:a","aac","-b:a","256k","-movflags","+faststart","-y",str(output),stderr=asyncio.subprocess.PIPE)
        try:
            _,err=await asyncio.wait_for(proc.communicate(),600)
            if proc.returncode:
                raise HTTPException(500,"No se pudo renderizar el clip")
            return FileResponse(output, media_type="video/mp4", filename="clip.mp4", background=BackgroundTask(output.unlink, missing_ok=True))
        except BaseException:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            output.unlink(missing_ok=True)
            raise

from fastapi.responses import StreamingResponse
import base64
import json
scan_lock=asyncio.Lock()

@router.get("/frames/{key}")
async def scan_frames(key:str, start:float=0):
    job=jobs.get(key,{})
    if job.get("status")!="ready":
        raise HTTPException(404)
    if not math.isfinite(start) or start<0:
        raise HTTPException(400)
    if scan_lock.locked():
        raise HTTPException(429,"Otro análisis está en curso")
    async def stream():
        async with scan_lock:
            proc=await asyncio.create_subprocess_exec("ffmpeg","-nostdin","-loglevel","error","-ss",str(start),"-i",job["source"],"-an","-sn","-vf","fps=1,crop=trunc(iw*0.32/2)*2:trunc(ih*0.16/2)*2:0:0,scale=640:-2","-c:v","mjpeg","-q:v","3","-threads","2","-f","image2pipe","pipe:1",stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
            buf=bytearray()
            t=start
            try:
                while True:
                    chunk=await asyncio.wait_for(proc.stdout.read(65536),90)
                    if not chunk: break
                    buf.extend(chunk)
                    while True:
                        a=buf.find(b"\xff\xd8")
                        b=buf.find(b"\xff\xd9",a+2) if a>=0 else -1
                        if b<0: break
                        frame=bytes(buf[a:b+2])
                        del buf[:b+2]
                        yield json.dumps({"t":t,"jpeg":base64.b64encode(frame).decode()})+"\n"
                        t+=1
                    if len(buf)>4*1024*1024:
                        raise RuntimeError("Fotograma inválido")
                await proc.wait()
                yield json.dumps({"done":proc.returncode==0})+"\n"
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
    return StreamingResponse(stream(),media_type="application/x-ndjson",headers={"X-Accel-Buffering":"no","Cache-Control":"no-store"})

analysis_tasks={}
async def background_scan(key):
    job=jobs[key]
    state=job["analysis"]
    proc=None
    baseline=None
    pending=None
    count=0
    first=0
    last=None
    t=0
    try:
        proc=await asyncio.create_subprocess_exec("ffmpeg","-nostdin","-loglevel","error","-i",job["source"],"-an","-sn","-vf","fps=1,crop=trunc(iw*0.32/2)*2:trunc(ih*0.16/2)*2:0:0,scale=640:-2,format=gray","-c:v","mjpeg","-q:v","3","-threads","2","-f","image2pipe","pipe:1",stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        buf=bytearray()
        while True:
            chunk=await asyncio.wait_for(proc.stdout.read(65536),90)
            if not chunk: break
            buf.extend(chunk)
            while True:
                a=buf.find(b"\xff\xd8")
                b=buf.find(b"\xff\xd9",a+2) if a>=0 else -1
                if b<0: break
                frame=bytes(buf[a:b+2])
                del buf[:b+2]
                if frame!=last:
                    ocr=await asyncio.create_subprocess_exec("tesseract","stdin","stdout","--psm","11","-c","tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-:",stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,env={**__import__("os").environ,"OMP_THREAD_LIMIT":"1"})
                    try:
                        out,_=await asyncio.wait_for(ocr.communicate(frame),10)
                    finally:
                        if ocr.returncode is None:
                            ocr.kill()
                            await ocr.wait()
                    raw=out.decode(errors="replace").upper()
                    matches=re.findall(r"\bLIN\s*([0-9]{1,2})\b|\b([0-9]{1,2})\s*LIN\b",raw)
                    score=int(matches[0][0] or matches[0][1]) if len(matches)==1 else None
                    last=frame
                if score is not None:
                    if pending==score: count+=1
                    else: pending,count,first=score,1,t
                    if count==2:
                        if baseline is None or score==0: baseline=score
                        elif score==baseline+1:
                            state["goals"].append({"time":max(0,first-1),"score":"LIN "+str(score)})
                            baseline=score
                else:
                    pending,count=None,0
                t+=1
                state["seconds"]=t
            if len(buf)>4*1024*1024: raise RuntimeError("Fotograma inválido")
        await proc.wait()
        if proc.returncode: raise RuntimeError("FFmpeg no pudo completar el análisis")
        state["status"]="done"
    except Exception as exc:
        state.update(status="error",error=str(exc))
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()

@router.post("/analyze/{key}")
async def start_analysis(key:str):
    job=jobs.get(key,{})
    if job.get("status")!="ready": raise HTTPException(404)
    if job.get("analysis",{}).get("status")=="running": return job["analysis"]
    if any(not task.done() for task in analysis_tasks.values()): raise HTTPException(429,"Otro análisis en curso")
    job["analysis"]={"status":"running","seconds":0,"goals":[]}
    analysis_tasks[key]=asyncio.create_task(background_scan(key))
    return job["analysis"]

@router.get("/analysis/{key}")
async def get_analysis(key:str):
    if key not in jobs: raise HTTPException(404)
    return jobs[key].get("analysis",{"status":"idle","seconds":0,"goals":[]})
