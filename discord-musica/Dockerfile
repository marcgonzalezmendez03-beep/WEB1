FROM denoland/deno:bin AS deno
FROM python:3.12-slim-bookworm
COPY --from=deno /deno /usr/local/bin/deno
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends libopus0 ca-certificates libatomic1 && rm -rf /var/lib/apt/lists/* && useradd --create-home music
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot.py links.py prueba.py ./
USER music
RUN deno --version && python prueba.py && python -c "import davey, subprocess, imageio_ffmpeg as f; subprocess.run([f.get_ffmpeg_exe(), '-version'], check=True)"
CMD ["python", "bot.py"]
