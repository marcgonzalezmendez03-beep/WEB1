FROM denoland/deno:bin AS deno
FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PORT=8000 SYNC_SECONDS=300 REQUIRE_POSTGRES=1
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 libopus0 util-linux ffmpeg tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY data ./data
COPY --from=frontend /app/dist ./dist
EXPOSE 8000
COPY --from=deno /deno /usr/local/bin/deno
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY draft_server/ ./draft_server/
RUN node -e "require('node:sqlite')"
COPY discord-musica/ ./discord-musica/
COPY start.sh ./
RUN useradd --create-home music && pip install --no-cache-dir -r discord-musica/requirements.txt && pip check && deno --version && python discord-musica/prueba.py && sh -n start.sh
CMD ["sh", "/app/start.sh"]
