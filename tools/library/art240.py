# Album art for the Innioasis Y2 (480x360): <album>.240x240.jpg (baseline) in each
# album folder.  Rockbox tries <album>.<W>x<H>.jpg for the size the theme draws
# (240x240 on the Y2 playing screen) before <album>.jpg, so the Y2 picks these and
# the iPod keeps using its 160px <album>.jpg; the full-size covers stay for Swinsian.
import os, io, csv, shutil, collections, mutagen
from PIL import Image
LIB = os.path.expanduser('~/Music/Library'); BAK = os.path.expanduser('~/Music/cover_originals')
LOG = os.path.expanduser('~/Music/Rockbox/album_art_240.csv')
AUD = ('.flac', '.mp3', '.m4a', '.ogg', '.opus')
def fix_path_part(s):                       # apps/misc.c fix_path_part()
    return ''.join("'" if c == '"' else '_' if c in '*/:<>?\\|' else c for c in s)
def source_image(d, tracks):
    for base in (d, os.path.dirname(d)):
        for f in sorted(os.listdir(base)):
            if f.lower() in ('cover.jpg', 'cover.jpeg', 'folder.jpg', 'cover.png', 'folder.png'):
                try: return Image.open(os.path.join(base, f))
                except Exception: pass
        if base != d: break
    for t in tracks:
        try:
            f = mutagen.File(t); data = None
            if getattr(f, 'pictures', None): data = f.pictures[0].data
            elif f.tags and 'covr' in f.tags: data = bytes(f.tags['covr'][0])
            elif f.tags:
                ap = [v for k, v in f.tags.items() if k.startswith('APIC')]
                if ap: data = ap[0].data
            if data: return Image.open(io.BytesIO(data))
        except Exception: pass
    return None
rows = []; stats = collections.Counter()
for y in sorted(os.listdir(LIB)):
    if not y.isdigit(): continue
    for d, _, fs in os.walk(os.path.join(LIB, y)):
        tracks = sorted(os.path.join(d, f) for f in fs if f.lower().endswith(AUD) and not f.startswith('._'))
        if not tracks: continue
        albums = set()
        for t in tracks:
            try: a = (mutagen.File(t, easy=True).get('album') or [''])[0]
            except Exception: a = ''
            if a: albums.add(a)
        im = source_image(d, tracks)
        if im is None: stats['no source'] += 1; continue
        im = im.convert('RGB'); im.thumbnail((240, 240), Image.LANCZOS)
        for a in sorted(albums):
            name = fix_path_part(a) + '.240x240.jpg'
            dst = os.path.join(d, name)
            if os.path.exists(dst):
                bak = os.path.join(BAK, os.path.relpath(dst, LIB))
                if not os.path.exists(bak):
                    os.makedirs(os.path.dirname(bak), exist_ok=True); shutil.copy2(dst, bak)
                stats['replaced existing'] += 1
            im.save(dst, 'JPEG', quality=88, optimize=True, progressive=False)
            rows.append([os.path.relpath(dst, LIB)]); stats['written'] += 1
with open(LOG, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['file']); w.writerows(rows)
print(dict(stats))
nonascii = [r[0] for r in rows if any(ord(c) > 127 for c in os.path.basename(r[0]))]
print('names with non-ASCII characters:', len(nonascii))
