"""Persistent club news. OCR creates drafts, never sporting results or a publication."""
import hmac
import html
import io
import re
import secrets
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from PIL import Image, ImageOps, UnidentifiedImageError

import admin_panel
from database import connect

router = APIRouter()
MAX_IMAGE = 8 * 1024 * 1024
MAX_PIXELS = 20_000_000


@contextmanager
def news_db():
    # Same durable database and PostgreSQL adapter as the existing club.
    Path(admin_panel.DB).parent.mkdir(parents=True, exist_ok=True)
    db = connect(admin_panel.DB)
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS editorial_news (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT NOT NULL,
            image BLOB NOT NULL, ocr TEXT NOT NULL, created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL, published_at TEXT
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS editorial_news_published ON editorial_news(published_at)")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def now():
    return datetime.now(timezone.utc).isoformat()


def normalize_image(raw):
    if not raw or len(raw) > MAX_IMAGE:
        raise HTTPException(422, "Sube una imagen JPG, PNG o WebP de hasta 8 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > MAX_PIXELS:
                raise ValueError("Unsupported image")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((2200, 2200))
            out = io.BytesIO()
            image.save(out, format="JPEG", quality=90, optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "No se pudo leer la imagen o supera el tamaño permitido.") from exc


def recognize(image):
    """Use the installed Tesseract binary; fail closed to an empty manual draft."""
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "spa+eng", "--psm", "11"],
            input=image, capture_output=True, timeout=16, check=False,
        )
        if result.returncode:
            return ""
        return result.stdout.decode("utf-8", errors="replace").strip()[:5000]
    except (OSError, subprocess.TimeoutExpired):
        return ""


def draft_from_ocr(text):
    # Extractive only. Do not infer opponents, dates, scores, winners or context.
    lines = [" ".join(line.split()) for line in text.splitlines()]
    lines = [line for line in lines if sum(c.isalpha() for c in line) >= 4]
    if not lines:
        return "", ""
    return lines[0][:160], "\n".join(lines[:12])[:2000]


def validate_id(news_id):
    if not re.fullmatch(r"[a-f0-9]{32}", news_id):
        raise HTTPException(404, "Noticia no encontrada")


def csrf_token(req):
    return admin_panel.signature("editorial:" + req.cookies.get("intocables_admin", ""))


def verify_form(req, csrf):
    admin_panel.guard(req)
    if not hmac.compare_digest(csrf_token(req).encode(), csrf.encode()):
        raise HTTPException(403, "Formulario caducado. Recarga la página.")


@router.get("/api/news")
def public_news():
    with news_db() as db:
        rows = db.execute(
            "SELECT id,title,summary,published_at FROM editorial_news WHERE published_at IS NOT NULL ORDER BY published_at DESC,id DESC LIMIT 100"
        ).fetchall()
    return {"news": [
        {"id": row[0], "title": row[1], "summary": row[2],
         "published_at": row[3], "image_url": "/api/news/" + row[0] + "/image"}
        for row in rows
    ]}


@router.get("/api/news/{news_id}/image")
def news_image(news_id: str, req: Request):
    validate_id(news_id)
    with news_db() as db:
        row = db.execute("SELECT image,published_at FROM editorial_news WHERE id=?", (news_id,)).fetchone()
    if not row or (not row[1] and not admin_panel.authorized(req)):
        raise HTTPException(404, "Imagen no encontrada")
    return Response(bytes(row[0]), media_type="image/jpeg",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def esc(value):
    return html.escape(str(value or ""), quote=True)


@router.get("/admin/news")
def admin_news(req: Request):
    admin_panel.guard(req)
    csrf = esc(csrf_token(req))
    with news_db() as db:
        rows = db.execute(
            "SELECT id,title,summary,ocr,published_at FROM editorial_news ORDER BY created_at DESC"
        ).fetchall()
    parts = [f"""<a href="/admin">← Panel de control</a>
        <h1>Actualidad del club</h1>
        <article><h2>Crear noticia desde una imagen</h2>
        <p>Sube una captura o foto. El OCR extrae texto visible y propone un titular y resumen.
        Revisa los datos antes de publicar: no se interpretan marcadores automáticamente.</p>
        <form action="/admin/news/create" method="post" enctype="multipart/form-data">
        <input type="hidden" name="csrf" value="{csrf}">
        <label>Imagen <input required type="file" name="image" accept="image/jpeg,image/png,image/webp"></label>
        <button>Extraer texto y crear borrador</button></form></article>"""]
    for row in rows:
        ident, title, summary, ocr, published = row
        parts.append(f"""<article id="{esc(ident)}">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:22px">
          <div><img src="/api/news/{esc(ident)}/image" alt="Imagen de la noticia" style="max-width:100%;max-height:400px;object-fit:contain;display:block">
          <p><strong>{'Publicada' if published else 'Borrador sin publicar'}</strong></p>
          <details><summary>Texto reconocido (sin verificar)</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">{esc(ocr) if ocr else 'No se ha podido reconocer texto. Redacta la noticia manualmente.'}</pre></details></div>
          <form action="/admin/news/{esc(ident)}/save" method="post" style="display:grid;align-content:start">
          <input type="hidden" name="csrf" value="{csrf}">
          <label>Titular<input name="title" maxlength="160" value="{esc(title)}" style="display:block;width:100%"></label>
          <label>Resumen<textarea name="summary" maxlength="2000" rows="7" style="display:block;width:100%">{esc(summary)}</textarea></label>
          <label><input type="checkbox" name="reviewed" value="yes"> He verificado el contenido y los resultados con la fuente original.</label>
          <div style="display:flex;flex-wrap:wrap;gap:8px"><button name="action" value="draft">Guardar como borrador</button><button name="action" value="publish">Publicar noticia</button></div>
          </form></div>
          <form method="post" action="/admin/news/{esc(ident)}/delete" onsubmit="return confirm('¿Eliminar esta noticia?')">
          <input type="hidden" name="csrf" value="{csrf}"><button style="margin-top:16px;background:#64333b;color:white">Eliminar</button></form></article>""")
    if not rows:
        parts.append("<p>Todavía no hay noticias. Las nuevas publicaciones aparecerán en la portada tras revisarlas.</p>")
    response = admin_panel.page("".join(parts), section="news")
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/admin/news/create")
def create_news(req: Request, csrf: str = Form(...), image: UploadFile = File(...)):
    verify_form(req, csrf)
    try:
        photo = normalize_image(image.file.read(MAX_IMAGE + 1))
    finally:
        image.file.close()
    ocr = recognize(photo)
    title, summary = draft_from_ocr(ocr)
    ident, stamp = secrets.token_hex(16), now()
    with news_db() as db:
        db.execute("INSERT INTO editorial_news (id,title,summary,image,ocr,created_at,updated_at,published_at) VALUES (?,?,?,?,?,?,?,NULL)",
                   (ident, title, summary, photo, ocr, stamp, stamp))
    return RedirectResponse("/admin/news#" + ident, status_code=303)


@router.post("/admin/news/{news_id}/save")
def save_news(news_id: str, req: Request, csrf: str = Form(...),
              title: str = Form(""), summary: str = Form(""),
              action: str = Form(...), reviewed: str = Form("")):
    verify_form(req, csrf)
    validate_id(news_id)
    title, summary = title.strip(), summary.strip()
    if len(title) > 160 or len(summary) > 2000 or action not in {"draft", "publish"}:
        raise HTTPException(422, "Campos de noticia no válidos")
    if action == "publish" and (reviewed != "yes" or not title or not summary):
        raise HTTPException(422, "Revisa el titular y el resumen y confirma la revisión antes de publicar.")
    stamp = now()
    with news_db() as db:
        row = db.execute("SELECT published_at FROM editorial_news WHERE id=?", (news_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Noticia no encontrada")
        db.execute("UPDATE editorial_news SET title=?,summary=?,updated_at=?,published_at=? WHERE id=?",
                   (title, summary, stamp, (row[0] or stamp) if action == "publish" else None, news_id))
    return RedirectResponse("/admin/news#" + news_id, status_code=303)


@router.post("/admin/news/{news_id}/delete")
def delete_news(news_id: str, req: Request, csrf: str = Form(...)):
    verify_form(req, csrf)
    validate_id(news_id)
    with news_db() as db:
        if not db.execute("DELETE FROM editorial_news WHERE id=?", (news_id,)).rowcount:
            raise HTTPException(404, "Noticia no encontrada")
    return RedirectResponse("/admin/news", status_code=303)

