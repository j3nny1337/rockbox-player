# Classify each album folder by whether Rockbox could show its art:
# embedded JPEG must be baseline; folder images cover/folder.{jpg,jpeg,bmp} must be baseline JPEG or BMP.
import os, sys, json, io, collections, mutagen
from mutagen.flac import FLAC, Picture
from mutagen.mp4 import MP4
from mutagen.id3 import ID3
import base64
LIB = os.path.expanduser('~/Music/Library')
AUD = ('.flac', '.mp3', '.m4a', '.ogg', '.opus')
def jpeg_kind(b):
    if not b or b[:2] != b'\xff\xd8': return 'png' if b[:4] == b'\x89PNG' else 'other'
    i = 2
    while i + 4 < len(b):
        if b[i] != 0xFF: i += 1; continue
        m = b[i+1]
        if m in (0xC0, 0xC1): return 'baseline'
        if m in (0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF): return 'progressive'
        if m == 0xD8 or 0xD0 <= m <= 0xD7 or m == 0x01: i += 2; continue
        i += 2 + int.from_bytes(b[i+2:i+4], 'big')
    return 'other'
def embedded(p):
    try:
        f = mutagen.File(p)
        if isinstance(f, FLAC):
            pics = f.pictures
            jp = [x for x in pics if x.mime == 'image/jpeg' or x.data[:2] == b'\xff\xd8']
            pick = ([x for x in jp if x.type == 3] or jp or pics or [None])[0]
            return jpeg_kind(pick.data) if pick else None
        if isinstance(f, MP4):
            c = (f.tags or {}).get('covr'); return jpeg_kind(bytes(c[0])) if c else None
        if p.lower().endswith('.mp3'):
            ap = [v for k, v in (f.tags or {}).items() if k.startswith('APIC')]
            return jpeg_kind(ap[0].data) if ap else None
        b = (f.tags or {}).get('metadata_block_picture')
        if b: return 'ogg-' + jpeg_kind(Picture(base64.b64decode(b[0])).data)  # Rockbox: no embedded art for Ogg/Opus
    except Exception as e:
        return 'error'
    return None
res = {}
for y in sorted(os.listdir(LIB)):
    if not y.isdigit(): continue
    for d, subs, fs in os.walk(os.path.join(LIB, y)):
        auds = [f for f in fs if f.lower().endswith(AUD) and not f.startswith('._')]
        if not auds: continue
        rel = os.path.relpath(d, LIB)
        emb = collections.Counter(embedded(os.path.join(d, f)) for f in auds)
        imgs = {}
        for base in (d, os.path.dirname(d)):
            for f in os.listdir(base):
                n = f.lower()
                if os.path.splitext(n)[0] in ('cover', 'folder') and n.endswith(('.jpg', '.jpeg', '.bmp')):
                    imgs[os.path.relpath(os.path.join(base, f), d)] = 'bmp' if n.endswith('.bmp') else jpeg_kind(open(os.path.join(base, f), 'rb').read(65536*4))
        ok_emb = emb.get('baseline', 0)
        ok_file = any(v in ('baseline', 'bmp') for v in imgs.values())
        res[rel] = dict(tracks=len(auds), emb=dict(emb), imgs=imgs, ok_emb=ok_emb, ok_file=ok_file)
json.dump(res, open('artcheck.json', 'w'), indent=1, ensure_ascii=False)
bad = {k: v for k, v in res.items() if not v['ok_file'] and v['ok_emb'] < v['tracks']}
print('album folders:', len(res), '| at least some tracks without displayable art:', len(bad))
c = collections.Counter()
for v in res.values():
    for k, n in v['emb'].items(): c[k] += n
print('embedded art kinds across tracks:', dict(c))
fk = collections.Counter(x for v in res.values() for x in v['imgs'].values())
print('cover/folder file kinds:', dict(fk))
for k, v in list(bad.items())[:15]: print('  ', k[:70], v['emb'], v['imgs'])
