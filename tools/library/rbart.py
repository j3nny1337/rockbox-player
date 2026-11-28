# Make every album show art in Rockbox (baseline JPEG only, no PNG, first matching file wins).
# usage: rbart.py [--go]
import os, sys, io, shutil, json, collections, mutagen
from PIL import Image
exec(open('artcheck.py').read().split('res = {}')[0])   # jpeg_kind(), embedded()
LIB = os.path.expanduser('~/Music/Library'); BAK = os.path.expanduser('~/Music/cover_originals')
GO = '--go' in sys.argv; MAXDIM = 1500
def ci_exists(d, name):
    """case-insensitive lookup like FAT: return actual filename or None"""
    try: names = {n.lower(): n for n in os.listdir(d)}
    except FileNotFoundError: return None
    return names.get(name.lower())
def fix_part(s): return s.replace('/', '_').replace('\\', '_').replace(':', '_').replace('*', '_').replace('?', '_').replace('"', '_').replace('<', '_').replace('>', '_').replace('|', '_')
def first_file(track):
    """replicates search_albumart_files() generic pass for one track"""
    d = os.path.dirname(track); stem = os.path.splitext(os.path.basename(track))[0]
    try: t = mutagen.File(track, easy=True); album = (t.tags.get('album') or [''])[0] if t and t.tags else ''
    except Exception: album = ''
    cands = [(d, stem + '.' + e) for e in ('jpeg', 'jpg', 'bmp')]
    if album: cands += [(d, fix_part(album) + '.' + e) for e in ('jpeg', 'jpg', 'bmp')]
    cands += [(d, 'cover.' + e) for e in ('jpeg', 'jpg', 'bmp')] + [(d, 'folder.jpg')]
    p = os.path.dirname(d)
    if album: cands += [(p, fix_part(album) + '.' + e) for e in ('jpeg', 'jpg', 'bmp')]
    cands += [(p, 'cover.' + e) for e in ('jpeg', 'jpg', 'bmp')]
    for dd, n in cands:
        real = ci_exists(dd, n)
        if real: return os.path.join(dd, real)
    return None
def kind(path):
    if path.lower().endswith('.bmp'): return 'bmp'
    return jpeg_kind(open(path, 'rb').read())
def best_source(folder, tracks):
    imgs = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(('.jpg', '.jpeg', '.png')) and not f.startswith('._')]
    pref = [p for p in imgs if any(k in os.path.basename(p).lower() for k in ('cover', 'folder', 'front'))]
    for p in sorted(pref or imgs, key=lambda p: -os.path.getsize(p)):
        try: return Image.open(p), p
        except Exception: pass
    for t in tracks:   # fall back to embedded art
        try:
            f = mutagen.File(t)
            data = None
            if hasattr(f, 'pictures') and f.pictures: data = f.pictures[0].data
            elif f.tags and 'covr' in f.tags: data = bytes(f.tags['covr'][0])
            elif f.tags:
                ap = [v for k, v in f.tags.items() if k.startswith('APIC')]
                if ap: data = ap[0].data
            if data: return Image.open(io.BytesIO(data)), t + ' (embedded)'
        except Exception: pass
    return None, None
def write_baseline(im, dst):
    im = im.convert('RGB')
    if max(im.size) > MAXDIM: im.thumbnail((MAXDIM, MAXDIM), Image.LANCZOS)
    im.save(dst, 'JPEG', quality=92, optimize=True, progressive=False)
plan = []; stats = collections.Counter()
for y in sorted(os.listdir(LIB)):
    if not y.isdigit(): continue
    for d, _, fs in os.walk(os.path.join(LIB, y)):
        tracks = sorted(os.path.join(d, f) for f in fs if f.lower().endswith(AUD) and not f.startswith('._'))
        if not tracks: continue
        need = {}
        for t in tracks:
            if embedded(t) == 'baseline': continue          # embedded art works, files never consulted
            ff = first_file(t)
            k = kind(ff) if ff else None
            if k in ('baseline', 'bmp'): continue
            need[ff or ''] = need.get(ff or '', 0) + 1
        if not need: stats['ok'] += 1; continue
        for ff, n in need.items():
            plan.append((d, ff, n, tracks)); stats['fix-reencode' if ff else 'fix-create'] += 1
print(dict(stats))
for d, ff, n, tracks in plan:
    rel = os.path.relpath(d, LIB)
    if ff:
        action = f're-encode {os.path.relpath(ff, LIB)}'
        if GO:
            bak = os.path.join(BAK, os.path.relpath(ff, LIB))
            os.makedirs(os.path.dirname(bak), exist_ok=True)
            if not os.path.exists(bak): shutil.copy2(ff, bak)
            write_baseline(Image.open(bak), ff)
    else:
        im, src = best_source(d, tracks)
        action = f'create cover.jpg from {os.path.relpath(src, LIB) if src else "NOTHING"}'
        if GO and im is not None: write_baseline(im, os.path.join(d, 'cover.jpg'))
    print(f'  [{n:2} tracks] {rel[:60]}: {action[:110]}')
