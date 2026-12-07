import json,collections
y=json.loads(open('../../yt_raw.json','rb').read().decode('utf-16'))
ch=y['chapters']
def chap(t):
    for c in ch:
        if c['start_time']<=t<c['end_time']: return c['title']
fin=json.load(open('moment_finder.json',encoding='utf8'))['data']['clusters']
cr=json.load(open('critic.json',encoding='utf8'))['data']
print('verdicts',collections.Counter(c['verdict'] for c in cr['candidates']))
print('code_risks',collections.Counter(r for c in cr['candidates'] for r in c['code_risks']))
print('critic risks',collections.Counter(r['code'] for c in cr['candidates'] for r in c['risks']))
print('pregate',collections.Counter(c['pregate']['estado'] for c in cr['candidates']))
print('critic_verdict vs final',collections.Counter((c['critic_verdict'],c['verdict_do_arbitro'],c['verdict']) for c in cr['candidates']))
print('adjust_struct present',sum(1 for c in cr['candidates'] if c.get('adjust_struct')))
print('regra_dura',cr['regra_dura'])
print()
rows=[]
cnt=collections.Counter()
for c in cr['candidates']:
    m=c['moment']; mid=(m['start']+m['end'])/2
    t=chap(m['start']); cnt[t]+=1
    rows.append((c['id'],c['votes'],'H' if c['heuristic'] else '-',round(m['start']),round(m['end']),round(c['dur']),c['verdict'],t[:30],c['moment'].get('category'),(c['moment'].get('title') or '')[:40]))
for r in sorted(rows,key=lambda r:r[3]): print(r)
print('capitulos YT cobertos',len(cnt),'de',len(ch))
print('capitulos sem candidato:',[c['title'] for c in ch if c['title'] not in cnt])
tot=sum(r[5] for r in rows); print('tempo tocado soma',tot,'s de 1484')
# ocupação
cov=0; iv=sorted((r[3],r[4]) for r in rows)
e=-1
for a,b in iv:
    a=max(a,e); 
    if b>a: cov+=b-a; e=b
print('cobertura temporal união',cov,'s =',round(cov/1484*100,1),'%')
# heurística quanto
print('clusters com votes=0 (só heurística):',sum(1 for c in fin if c['votes']==0))
