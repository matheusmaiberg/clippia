import sys,json,time,collections
sys.path.insert(0,'.')
from core.contracts import UnitIndex
from factories.moments import heuristic
B='C:/Users/mathe/Videos/Cortes/podcast/double-coverage/david-benavidez/.clippia/'
idx=UnitIndex.from_doc(json.load(open(B+'cache/stages/units/46dd2d43b3c70d85.json',encoding='utf8')))
y=json.loads(open(B+'yt_raw.json','rb').read().decode('utf-16')); ch=y['chapters']
ex=[(r['start'],r['end']) for r in json.load(open(B+'exclusoes.json',encoding='utf8'))['ranges']]
for top in (10,25,40):
    t0=time.perf_counter()
    ms=heuristic.find_moments(idx,top=top,exclude=ex)
    dt=time.perf_counter()-t0
    caps=collections.Counter()
    for m in ms:
        for c in ch:
            if c['start_time']<=m['start']<c['end_time']: caps[c['title']]+=1
    print(f'top={top}: n={len(ms)} caps={len(caps)}/20 dur_med={sorted(round(m["end"]-m["start"]) for m in ms)[len(ms)//2]} {dt:.2f}s')
    if top==40: print(sorted(round(m['start']) for m in ms))
