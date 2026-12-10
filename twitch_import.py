import asyncio
import re
import tempfile
import os
import shutil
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

async def download_vod(key, vod):
    job = jobs[key]
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp", "--no-playlist", "--no-progress", "--no-warnings",
            "-f", "best", "--downloader", "native",
            "--hls-use-mpegts", "--remux-video", "mp4",
            "-o", str(root / (key + ".%(ext)s")),
            "https://www.twitch.tv/videos/" + vod,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        deadline = time.monotonic() + int(os.getenv('VOD_DOWNLOAD_TIMEOUT', '21600'))
        while proc.returncode is None:
            if time.monotonic() > deadline:
                raise RuntimeError("La descarga ha superado el tiempo máximo configurado")
            if shutil.disk_usage(root).free < 512 * 1024 * 1024:
                raise RuntimeError("Espacio insuficiente en el servidor para este directo")
            job["downloaded_bytes"] = sum(p.stat().st_size for p in root.glob(key+"*") if p.is_file())
            try:
                await asyncio.wait_for(proc.wait(), 2)
            except asyncio.TimeoutError:
                pass
        if proc.returncode or not (root / (key+".mp4")).is_file():
            raise RuntimeError("No se pudo importar el VOD público de Twitch")
        job["status"] = "ready"
    except Exception as exc:
        job.update(status="error", error=str(exc))
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
        if job["status"] != "ready":
            for p in root.glob(key+"*"):
                p.unlink(missing_ok=True)
        job["finished"] = time.time()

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
    return jobs[key]

@router.get("/video/{key}")
async def video(key: str):
    if jobs.get(key, {}).get("status") != "ready":
        raise HTTPException(404)
    return FileResponse(root / (key+".mp4"), media_type="video/mp4")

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
        proc=await asyncio.create_subprocess_exec("ffmpeg","-hide_banner","-loglevel","error","-ss",str(body.start),"-i",str(root/(key+".mp4")),"-t",str(body.end-body.start),"-vf",vf,"-c:v","libx264","-preset","fast","-crf","17","-maxrate",str({720:8,1080:16,1440:28}[q])+"M","-bufsize",str({720:16,1080:32,1440:56}[q])+"M","-pix_fmt","yuv420p","-threads","2","-c:a","aac","-b:a","256k","-movflags","+faststart","-y",str(output),stderr=asyncio.subprocess.PIPE)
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
