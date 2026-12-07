import sys,json,glob,collections
sys.path.insert(0,'.')
from core.contracts import UnitIndex,HOOK_MAX_S,HOOK_TOL_S
from core.paths import Campaign
from core import campaign_cfg
from factories.moments import llm as mllm
from factories.agents.swarm.agentes import moment_finder as mf, fit, evidence
from factories.agents.swarm import runner
from factories.edit import resolve
B='C:/Users/mathe/Videos/Cortes/podcast/double-coverage/david-benavidez/.clippia/'
c=Campaign.find('david-benavidez')
idx=UnitIndex.from_doc(json.load(open(B+'cache/stages/units/46dd2d43b3c70d85.json',encoding='utf8')))
words=resolve.load_words(c,'benavidez')
mp=json.load(open(B+'runs/20261206-012102_swarm/episode_map.json',encoding='utf8'))['data']
stories=mp['stories']; g=runner.load_graph()
params=runner._params(g,[p for p in g['phases'] if p['id']=='moment_finder'][0],c,None)
print('params fit_enabled',params.get('fit_enabled',True),'t_min',params['t_min'])
tot=collections.Counter()
for name,pre in {'ultra':'1b86bb39','lightning':'d0f396a0','superVL':'20cc7a40'}.items():
    j=json.load(open(glob.glob(B+f'cache/llm/_cache_bak_20261207-012825/{pre}*.json')[0],encoding='utf8'))
    raws,acts=mf.prepare(idx,j['data']['moments'],stories,words,params,fit.names_from_map(mp))
    moments,stats=mllm.ingest(idx,raws,t_min=params['t_min'],top=12,hook_max=HOOK_MAX_S+HOOK_TOL_S)
    print(name,'recebidos',len(j['data']['moments']),'pos-prepare',len(raws),'validos',len(moments),dict(acts),{k:v for k,v in stats.items() if k!='erros' and v})
    for e in stats['erros'][:6]: print('   ',e[:110])
    tot.update({'rec':len(j['data']['moments']),'val':len(moments)})
print(tot)
