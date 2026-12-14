#!/bin/sh
set -eu
if [ -n "${DISCORD_TOKEN:-}" ]; then
  (
    while true; do
      start=$(date +%s)
      env -i PATH="$PATH" HOME=/home/music PYTHONUNBUFFERED=1 DISCORD_TOKEN="$DISCORD_TOKEN" \
        setpriv --reuid=music --regid=music --init-groups --no-new-privs python /app/discord-musica/bot.py || :
      if [ $(($(date +%s) - start)) -lt 30 ]; then delay=120; else delay=10; fi
      echo "Discord desconectado. Reintento en ${delay}s."
      sleep "$delay"
    done
  ) &
else
  echo 'Música desactivada. Falta DISCORD_TOKEN.'
fi
unset DISCORD_TOKEN
exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}"
