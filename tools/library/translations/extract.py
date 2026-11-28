# usage: extract.py <album dir>... -> prints JSON {album: {file: [unique lines needing review]}}
import os, re, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TS = re.compile(r'^((?:\[\d+:\d+(?:[.:]\d+)?\])+)(.*)$')
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'langscan.py')).read().split('res = {}')[0])
out = {}
for album in sys.argv[1:]:
    seen = set(); files = {}
    for f in sorted(os.listdir(album)):
        if not f.endswith('.lrc'): continue
        lines = []
        for l in open(os.path.join(album, f), encoding='utf-8-sig'):
            m = TS.match(l.strip())
            if not m: continue
            t = m.group(2).strip()
            if not t or t in seen: continue
            if line_lang(t) in (None, 'en'): continue
            seen.add(t); lines.append(t)
        if lines: files[f] = lines
    out[os.path.basename(album)] = files
print(json.dumps(out, ensure_ascii=False, indent=1))
