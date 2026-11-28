import os, sys, json, re, time, urllib.request, urllib.parse, threading
from concurrent.futures import ThreadPoolExecutor
import mutagen
from mutagen.flac import FLAC
from mutagen.id3 import USLT, SYLT
from mutagen.mp4 import MP4
LIB = os.path.expanduser('~/Music/Library')
EXT = ('.flac', '.mp3', '.m4a', '.opus', '.ogg')
UA = 'music-library-lyrics/1.0'
GO = '--go' in sys.argv
roots = [a for a in sys.argv[1:] if not a.startswith('--')] or [LIB]
lock = threading.Lock()
stats = {}
log = open('lyrics_log.tsv', 'a')

def api(path, q):
    url = 'https://lrclib.net/api/' + path + '?' + urllib.parse.urlencode(q)
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            time.sleep(2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    return 'ERR'

def first(t, *keys):
    for k in keys:
        v = t.get(k)
        if v: return str(v[0]) if isinstance(v, list) else str(v)
    return ''

def info(p):
    m = mutagen.File(p, easy=True)
    if m is None: return None
    t = m.tags or {}
    return dict(artist=first(t, 'artist', 'albumartist'), title=first(t, 'title'),
                album=first(t, 'album'), dur=int(round(m.info.length)))

def clean(s):
    s = re.sub(r'\s*[\(\[](feat|ft|with)\.?[^\)\]]*[\)\]]', '', s, flags=re.I)
    s = re.sub(r'\s*[\(\[][^\)\]]*(remaster|version|mono|stereo|mix|edit|live|demo|bonus)[^\)\]]*[\)\]]', '', s, flags=re.I)
    s = re.sub(r'\s+-\s+.*(remaster|version|mono|stereo|mix|edit).*$', '', s, flags=re.I)
    return s.strip()

def lookup(i):
    a1 = i['artist'].split(';')[0]
    a2 = re.split(r'\s*(,|&| feat\.? | ft\.? | x | and )\s*', a1, flags=re.I)[0]
    tries = []
    for a in dict.fromkeys([a1, a2]):
        for t in dict.fromkeys([i['title'], clean(i['title'])]):
            tries.append((a, t))
    for a, t in tries:
        r = api('get', dict(artist_name=a, track_name=t, album_name=i['album'], duration=i['dur']))
        if r == 'ERR': return 'ERR'
        if r and (r.get('syncedLyrics') or r.get('plainLyrics') or r.get('instrumental')): return r
    for a, t in tries:
        rs = api('search', dict(artist_name=a, track_name=t))
        if rs == 'ERR': return 'ERR'
        ok = [x for x in (rs or []) if x.get('duration') and abs(x['duration'] - i['dur']) <= 3]
        ok.sort(key=lambda x: (not x.get('syncedLyrics'), not x.get('plainLyrics'), abs(x['duration'] - i['dur'])))
        if ok and (ok[0].get('syncedLyrics') or ok[0].get('plainLyrics') or ok[0].get('instrumental')): return ok[0]
    return None

def has_embedded(p):
    m = mutagen.File(p)
    if m is None or m.tags is None: return False
    if isinstance(m, MP4): return bool(m.tags.get('\xa9lyr'))
    if p.lower().endswith('.mp3'): return any(k.startswith('USLT') for k in m.tags.keys())
    return any(k.lower() in ('lyrics', 'unsyncedlyrics') for k in m.tags.keys())

def embed(p, text):
    m = mutagen.File(p)
    if isinstance(m, MP4): m.tags['\xa9lyr'] = [text]
    elif p.lower().endswith('.mp3'):
        if m.tags is None: m.add_tags()
        m.tags.add(USLT(encoding=3, lang='eng', desc='', text=text))
    else: m['LYRICS'] = text
    m.save()

def bump(k):
    with lock: stats[k] = stats.get(k, 0) + 1

def do(p):
    lrc = os.path.splitext(p)[0] + '.lrc'
    try:
        has_lrc = os.path.exists(lrc)
        if has_lrc and has_embedded(p): bump('already'); return
        i = info(p)
        if not i or not i['title']: bump('no tags'); return
        if has_lrc:  # sidecar exists: just embed it
            if GO: embed(p, open(lrc, encoding='utf-8', errors='replace').read())
            bump('embedded existing lrc'); return
        r = lookup(i)
        if r == 'ERR': bump('error'); res = 'error'
        elif not r: bump('not found'); res = 'not found'
        elif r.get('instrumental'): bump('instrumental'); res = 'instrumental'
        else:
            syn, pl = r.get('syncedLyrics'), r.get('plainLyrics')
            if GO:
                if syn:
                    open(lrc, 'w', encoding='utf-8').write(syn)
                embed(p, syn or pl)
            res = 'synced' if syn else 'plain only'; bump(res)
        with lock:
            log.write(f"{res}\t{os.path.relpath(p, LIB)}\n"); log.flush()
    except Exception as e:
        bump('error'); 
        with lock: log.write(f"error {e!r}\t{p}\n"); log.flush()


files = [a for a in roots if os.path.isfile(a)]
roots = [a for a in roots if os.path.isdir(a)]
for root in roots:
    for d, _, fs in os.walk(root):
        files += [os.path.join(d, f) for f in fs if f.lower().endswith(EXT) and not f.startswith('._')]
files.sort()
print(len(files), 'tracks', flush=True)
n = 0
with ThreadPoolExecutor(4) as ex:
    for _ in ex.map(do, files):
        n += 1
        if n % 250 == 0: print(n, stats, flush=True)
print('DONE', stats, flush=True)
