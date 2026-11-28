# usage: apply.py <album dir in Library> <translations.json> [--mirror <copy of album dir>] [--dry]
# Adds English translations under non-English .lrc lines (same time stamps, [tr:en] header).
# Originals are kept once in ~/Music/lrc_originals/<path in Library> and every run rebuilds
# from them, so re-running never stacks translations.
import os, re, sys, json, shutil
LIB = os.path.expanduser('~/Music/Library')
BAK = os.path.expanduser('~/Music/lrc_originals')
TS = re.compile(r'^((?:\[\d+:\d+(?:[.:]\d+)?\])+)(.*)$')
META = re.compile(r'^\[[a-zA-Z]+:.*\]$')
args = sys.argv[1:]
dry = '--dry' in args
mirror = args[args.index('--mirror') + 1] if '--mirror' in args else None
album, tjson = args[0], args[1]
tr = json.load(open(tjson, encoding='utf-8'))
changed = added = 0
for f in sorted(os.listdir(album)):
    if not f.endswith('.lrc'): continue
    path = os.path.join(album, f)
    bak = os.path.join(BAK, os.path.relpath(path, LIB))
    src = bak if os.path.exists(bak) else path
    lines = open(src, encoding='utf-8-sig').read().splitlines()
    out, n = [], 0
    for l in lines:
        if l.strip().lower().startswith('[tr:'):
            continue
        out.append(l)
        m = TS.match(l.strip())
        if not m: continue
        text = m.group(2).strip()
        t = tr.get(text)
        if t and t.strip() and t.strip() != text:
            out.append(m.group(1) + t.strip()); n += 1
    if n == 0:
        continue
    # [tr:en] goes after any leading metadata tags, before the first timed line
    i = 0
    while i < len(out) and (META.match(out[i].strip()) or not out[i].strip()) and not TS.match(out[i].strip()):
        i += 1
    out.insert(i, '[tr:en]')
    changed += 1; added += n
    if dry: continue
    if not os.path.exists(bak):
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        shutil.copy2(path, bak)
    data = '\n'.join(out) + '\n'
    open(path, 'w', encoding='utf-8').write(data)
    if mirror and os.path.exists(os.path.join(mirror, f)):
        open(os.path.join(mirror, f), 'w', encoding='utf-8').write(data)
print(f'{os.path.basename(album)}: {changed} files, {added} translated lines' + (' (dry run)' if dry else ''))
