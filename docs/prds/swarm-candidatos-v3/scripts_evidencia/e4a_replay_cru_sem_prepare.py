import sys,json,collections
sys.path.insert(0,'.')
from core.contracts import UnitIndex,validate_moment,part_indices,DUR_MIN,DUR_MAX,HOOK_MAX_S
B='C:/Users/mathe/Videos/Cortes/podcast/double-coverage/david-benavidez/.clippia/'
idx=UnitIndex.from_doc(json.load(open(B+'cache/stages/units/46dd2d43b3c70d85.json',encoding='utf8')))
print('units',len(idx.units),'dur',idx.units[-1].end)
files={'ultra':'1b86bb39','lightning':'d0f396a0','superVL':'20cc7a40'}
import glob
allv={}
for name,pre in files.items():
    f=glob.glob(B+f'cache/llm/_cache_bak_20261207-012825/{pre}*.json')[0]
    j=json.load(open(f,encoding='utf8')); ms=j['data']['moments']
    print('\n==',name,'n',len(ms),'usage',j['usage'])
    out=[]
    for k,r in enumerate(ms):
        try:
            ks=[x for p in r['parts'] for x in part_indices(idx,p)]
            c=dict(r,id='?',u_start=idx.units[min(ks)].uid,u_end=idx.units[max(ks)].uid)
            errs=validate_moment(c,idx,DUR_MIN,DUR_MAX,HOOK_MAX_S)
            played=sum(idx.units[x].end-idx.units[x].start for x in set(ks))
            t0=idx.units[min(ks)].start;t1=idx.units[max(ks)].end
            out.append((k+1,round(t0),round(t1),round(played),'OK' if not errs else errs[0][:70], r.get('category')))
            allv.setdefault(name,[]).append((t0,t1,set(ks),not errs))
        except Exception as e:
            out.append((k+1,'ERR',str(e)[:60]))
    for o in out: print(o)
# overlap entre votantes (intervalo de história)
names=list(allv)
def ov(a,b):
    i=len(a[2]&b[2]); return i/max(min(len(a[2]),len(b[2])),1)
for i in range(3):
  for j in range(i+1,3):
    n=sum(1 for a in allv[names[i]] for b in allv[names[j]] if ov(a,b)>=0.5)
    print(names[i],names[j],'pares com overlap>=50%:',n)
allspan=[(a[0],a[1]) for n in names for a in allv[n]]
cov=set()
for a,b in allspan:
    for t in range(int(a),int(b)): cov.add(t)
print('segundos do episódio tocados por ALGUM voto bruto:',len(cov),'de 1484')
# tempo medio de historia
