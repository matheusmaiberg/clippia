"""E6: lacunas da transcrição x RMS do áudio. Rodar de app/: py -3.12 ../docs/prds/swarm-candidatos-v3/scripts_evidencia/e6_lacunas_transcricao.py"""
import sys,json,wave,numpy as np
sys.path.insert(0,'.')
from core.contracts import UnitIndex
B='C:/Users/mathe/Videos/Cortes/podcast/double-coverage/david-benavidez/'
idx=UnitIndex.from_doc(json.load(open(B+'.clippia/cache/stages/units/46dd2d43b3c70d85.json',encoding='utf8')))
U=idx.units
w=wave.open(B+'transcricao/audio/benavidez.wav'); sr=w.getframerate()
a=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768
rms=lambda t0,t1: round(float(20*np.log10(np.sqrt((a[int(t0*sr):int(t1*sr)]**2).mean())+1e-9)),1)
print('fala normal 100-150:',rms(100,150),'| 800-850:',rms(800,850))
for x,y in zip(U,U[1:]):
    if y.start-x.end>=6: print('lacuna',round(x.end),'-',round(y.start),'=',round(y.start-x.end),'s  RMS',rms(x.end,y.start),'dBFS')
