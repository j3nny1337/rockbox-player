# merge all chunk_*.tsv (id<TAB>translation) into per-album JSON maps and apply them
import json,glob,os,subprocess,collections
idx=json.load(open('index.json'))
per=collections.defaultdict(dict)
for f in sorted(glob.glob('chunk_*.tsv')):
    for line in open(f,encoding='utf-8'):
        line=line.rstrip('\n')
        if not line.strip() or '\t' not in line: continue
        i,t=line.split('\t',1)
        e=idx[int(i)]
        if t.strip(): per[e['album']][e['text']]=t.strip()
LIB=os.path.expanduser('~/Music/Library')
os.makedirs('maps',exist_ok=True)
for a,m in per.items():
    p=os.path.join('maps',a.replace('/','__')+'.json'); json.dump(m,open(p,'w'),ensure_ascii=False,indent=0)
    subprocess.run(['python3','apply.py',os.path.join(LIB,a),p])
