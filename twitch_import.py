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

async def download_vod(key, vod):
    job = jobs[key]
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp", "--no-playlist", "--no-progress", "--no-warnings",
            "-f", "best[height<=720]/best", "--downloader", "native",
            "--hls-use-mpegts", "--remux-video", "mp4",
            "-o", str(root / (key + ".%(ext)s")),
            "https://www.twitch.tv/videos/" + vod,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        deadline = time.monotonic() + 1800
        while proc.returncode is None:
            if time.monotonic() > deadline or sum(p.stat().st_size for p in root.glob(key+"*") if p.is_file()) > 2_000_000_000:
                raise RuntimeError("El vídeo supera el límite de tiempo o tamaño")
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
        if job.get("finished", time.time()) < time.time()-3600:
            for p in root.glob(key+"*"):
                p.unlink(missing_ok=True)
            del jobs[key]
    if any(j["status"] == "loading" for j in jobs.values()) or len(jobs) >= 2:
        raise HTTPException(429, "Importador ocupado; inténtalo más tarde")
    key = secrets.token_hex(16)
    jobs[key] = {"status":"loading"}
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
