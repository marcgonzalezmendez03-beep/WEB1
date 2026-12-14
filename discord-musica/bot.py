import asyncio
import os
from collections import defaultdict
import discord
from discord import app_commands
from imageio_ffmpeg import get_ffmpeg_exe
from yt_dlp import YoutubeDL
from links import video

class Music(discord.Client):
    async def setup_hook(self):
        await tree.sync()
        print('Comandos registrados.')

client = Music(intents=discord.Intents.default(), allowed_mentions=discord.AllowedMentions.none())
tree = app_commands.CommandTree(client)
@client.event
async def on_ready():
    print(f"Conectado a Discord como {client.user}. Servidores: {len(client.guilds)}")

sessions = {}
locks = defaultdict(asyncio.Lock)

def extract(url):
    with YoutubeDL(dict(format='bestaudio[protocol=https]/best[protocol=https]',
                         noplaylist=True, quiet=True, socket_timeout=12, retries=2)) as y:
        data = y.extract_info(url, download=False)
        return data['url'], data['title'][:140]

class Player:
    def __init__(self, voice):
        self.voice = voice
        self.queue = asyncio.Queue(50)
        self.current = None
        self.worker = asyncio.create_task(self.run())

    async def run(self):
        gid = self.voice.guild.id
        loop = asyncio.get_running_loop()
        try:
            while True:
                try:
                    url, channel = await asyncio.wait_for(self.queue.get(), 120)
                except asyncio.TimeoutError:
                    async with locks[gid]:
                        if self.queue.empty():
                            return
                    continue
                self.current = url
                try:
                    stream, title = await asyncio.wait_for(asyncio.to_thread(extract,url), 60)
                    self.current = title
                    done = asyncio.Event()
                    errors = []
                    def finish(error, event=done, log=errors):
                        if error:
                            log.append(error)
                        loop.call_soon_threadsafe(event.set)
                    source = discord.FFmpegOpusAudio(stream, executable=get_ffmpeg_exe(),
                        before_options='-nostdin -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -rw_timeout 15000000',
                        options='-vn')
                    try:
                        self.voice.play(source, after=finish)
                    except Exception:
                        source.cleanup()
                        raise
                    await announce(channel, '🎵 Sonando · ' + discord.utils.escape_markdown(title))
                    await done.wait()
                    if errors:
                        raise RuntimeError()
                except Exception as exc:
                    print('Error de audio', type(exc).__name__)
                    await announce(channel, 'No he podido reproducir ese vídeo. Prueba otro enlace público.')
                finally:
                    self.current = None
        except asyncio.CancelledError:
            raise
        finally:
            if sessions.get(gid) is self:
                sessions.pop(gid)
                await self.voice.disconnect(force=True)

async def announce(channel, message):
    try:
        await channel.send(message)
    except discord.HTTPException:
        pass

@tree.command(description='Añade un vídeo de YouTube a la cola')
@app_commands.guild_only()
async def play(interaction: discord.Interaction, enlace: str):
    url = video(enlace)
    if not url:
        return await interaction.response.send_message('Pega el enlace HTTPS de un vídeo de YouTube.', ephemeral=True)
    await interaction.response.defer()
    gid = interaction.guild_id
    async with locks[gid]:
        state = interaction.user.voice
        if not state or not isinstance(state.channel, discord.VoiceChannel):
            return await interaction.followup.send('Entra primero en un canal de voz normal.')
        player = sessions.get(gid)
        if player and not player.voice.is_connected():
            await close(gid)
            player = None
        if not player:
            voice = await state.channel.connect(timeout=20, self_deaf=True)
            player = sessions[gid] = Player(voice)
        if player.voice.channel != state.channel:
            return await interaction.followup.send('Estoy en otro canal de voz.')
        if player.queue.full():
            return await interaction.followup.send('La cola está llena (50 vídeos).')
        player.queue.put_nowait((url, interaction.channel))
        await interaction.followup.send(f'En cola · <{url}>')

async def close(gid):
    p = sessions.pop(gid)
    p.worker.cancel()
    await asyncio.gather(p.worker, return_exceptions=True)
    await p.voice.disconnect(force=True)

async def control(i, action):
    await i.response.defer()
    async with locks[i.guild_id]:
        p = sessions.get(i.guild_id)
        if not p:
            msg = 'No hay sesión activa.'
        elif not i.user.voice or i.user.voice.channel != p.voice.channel:
            msg = 'Entra en mi canal de voz para controlar la música.'
        elif action == 'cola':
            lines = [f'{n}. <{url}>' for n,(url,_) in enumerate(list(p.queue._queue)[:10],1)]
            msg = '\n'.join([f'Ahora · {p.current or "En espera"}', f'Pendientes · {p.queue.qsize()}'] + lines)
        elif action == 'salir':
            await close(i.guild_id)
            msg = 'Cola vaciada. Hasta pronto.'
        elif action == 'pausa' and p.voice.is_playing():
            p.voice.pause()
            msg = '⏸️ En pausa.'
        elif action == 'seguir' and p.voice.is_paused():
            p.voice.resume()
            msg = '▶️ Reanudado.'
        elif action == 'saltar' and (p.voice.is_playing() or p.voice.is_paused()):
            p.voice.stop()
            msg = '⏭️ Vídeo saltado.'
        else:
            msg = 'Ese control no está disponible ahora.'
    await i.followup.send(msg)

def register(name, description):
    @tree.command(name=name, description=description)
    @app_commands.guild_only()
    async def command(interaction: discord.Interaction):
        await control(interaction, name)

register('cola','Muestra el vídeo actual y los diez siguientes')
register('pausa','Pausa el audio')
register('seguir','Reanuda el audio')
register('saltar','Pasa al siguiente vídeo')
register('salir','Vacía la cola y desconecta el bot')

@tree.error
async def error(i, exc):
    print(type(getattr(exc,'original',exc)).__name__)
    send = i.followup.send if i.response.is_done() else i.response.send_message
    await send('No se pudo completar. Comprueba los permisos de voz y texto del bot.', ephemeral=True)

if __name__ == '__main__':
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise SystemExit("Falta el secreto DISCORD_TOKEN")
    client.run(token, reconnect=True)
