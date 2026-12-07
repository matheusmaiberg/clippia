import sys,json
sys.path.insert(0,'.')
from core.contracts import UnitIndex
from factories.moments import heuristic
B='C:/Users/mathe/Videos/Cortes/podcast/double-coverage/david-benavidez/.clippia/'
idx=UnitIndex.from_doc(json.load(open(B+'cache/stages/units/46dd2d43b3c70d85.json',encoding='utf8')))
ex=[(r['start'],r['end']) for r in json.load(open(B+'exclusoes.json',encoding='utf8'))['ranges']]
H=heuristic.find_moments(idx,top=25,exclude=ex)
cr=json.load(open(B+'runs/20261206-012102_swarm/critic.json',encoding='utf8'))['data']['candidates']
C=[(c['moment']['start'],c['moment']['end']) for c in cr]
def ov(a,b): return max(0,min(a[1],b[1])-max(a[0],b[0]))
hit=0; miss=[]
for m in H:
    w=(m['start'],m['end']); best=max(ov(w,c)/(w[1]-w[0]) for c in C)
    if best>=0.5: hit+=1
    else: miss.append((round(m['start']),round(m['end']),round(best,2)))
print('silver recall (janela heurística coberta >=50% por candidato do crítico):',hit,'/',len(H)); print('perdidas',miss)
gold={'C01':(169.05,204.53),'C02':(114.67,164.37)}
for k,g in gold.items(): print(k,'coberto por',[(round(c[0]),round(c[1])) for c in C if ov(g,c)/(g[1]-g[0])>=0.5])
