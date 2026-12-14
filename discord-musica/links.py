import re
from urllib.parse import urlsplit, parse_qs

def video(link):
    try:
        u = urlsplit(link.strip())
        if u.scheme != 'https' or u.username is not None:
            return
        path = u.path.rstrip('/')
        if u.hostname == 'youtu.be':
            key = path[1:]
        elif u.hostname in ('youtube.com','www.youtube.com','music.youtube.com','m.youtube.com'):
            if path == '/watch':
                key = parse_qs(u.query).get('v',[''])[0]
            elif path.startswith(('/shorts/','/live/','/embed/')):
                key = path.split('/',2)[2]
            else:
                return
        else:
            return
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', key):
            return 'https://www.youtube.com/watch?v=' + key
    except ValueError:
        return
