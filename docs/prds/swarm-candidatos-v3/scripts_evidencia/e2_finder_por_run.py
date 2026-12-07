import json,sys
for run in ['20261206-012041_swarm','20261206-012102_swarm']:
    j=json.load(open(f'{run}/moment_finder.json',encoding='utf8'));d=j['data']
    print('==',run,'finder req',j['requests'],'wall',j['wall_s'],'n_voters_ok',d['n_voters_ok'],'n_raw',d['n_raw'],'clusters',len(d['clusters']))
    print(json.dumps(d['metrics'],ensure_ascii=False)[:900])
    for v in d['voters']: print({k:v[k] for k in ('model','recebidos','validos','wall_s','descartes','gancho')})
    print('pregate',{k:d['pregate'][k] for k in ('limpos','consertados','anotados')}, 'heur',d['heuristic']['n'])
    print('top-level keys',list(d.keys()))
    import collections
    print('votes dist',collections.Counter(c['votes'] for c in d['clusters']))
    print('dur',sorted(round(c['dur']) for c in d['clusters']))
