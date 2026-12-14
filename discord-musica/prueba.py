import asyncio
from unittest.mock import AsyncMock, Mock, patch
import bot

url = 'https://www.youtube.com/watch?v=abcdefghijk'
for link in [url, 'https://youtu.be/abcdefghijk?t=1','https://music.youtube.com/watch?v=abcdefghijk&list=xyz','https://youtube.com/shorts/abcdefghijk']:
    assert bot.video(link) == url
for link in ['file:///etc/hosts', 'https://youtu.be.evil/abcdefghijk','https://youtube.com/playlist?list=xyz','https://youtu.be/abc']:
    assert not bot.video(link)
assert len(bot.tree.get_commands()) == 6

async def test():
    voice = Mock()
    voice.guild.id = 1
    voice.disconnect = AsyncMock()
    voice.play.side_effect = lambda src, after: after(None)
    channel = AsyncMock()
    with patch.object(bot,'extract',return_value=('audio','Tema')), patch.object(bot.discord,'FFmpegOpusAudio'):
        p = bot.sessions[1] = bot.Player(voice)
        for _ in range(2):
            p.queue.put_nowait((url,channel))
        for _ in range(100):
            await asyncio.sleep(.01)
            if voice.play.call_count == 2 and not p.current:
                break
        assert voice.play.call_count == 2
        await bot.close(1)
        voice.disconnect.assert_awaited_once()
        assert not bot.sessions
asyncio.run(test())
print('OK')
