import json,glob,os,sys
base=os.getcwd()
for run in sorted(glob.glob('*_swarm')):
    print("=====",run)
    for f in sorted(glob.glob(run+'/*.json')):
        n=os.path.basename(f)
        try: j=json.load(open(f,encoding='utf8'))
        except Exception as e: print(n,'ERR',e); continue
        if j.get('schema')=='swarm_phase/1':
            d=j.get('data',{})
            print(f"{n:28s} ts={j['created']} req={j.get('requests')} wall={j.get('wall_s')} sch={d.get('schema')} ver={j.get('agent_version')} sha={j['input_sha1'][:8]} calls={[ (c['task'],c.get('cache'),c['model'].split('/')[-1][:22]) for c in j.get('calls',[])]}")
        else:
            print(n,list(j.keys())[:8] if isinstance(j,dict) else type(j))
