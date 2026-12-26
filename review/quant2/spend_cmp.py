import json,pickle,heapq,collections,sys
from mysim2 import *
ev,_=pickle.load(open('ev.pkl','rb')); evc=pickle.load(open('evcom.pkl','rb'))
inst={i['symbol']:i for i in json.load(open('/private/tmp/claude-501/s/572684794412/scratchpad/work/sq-quant-2/engine/data/instruments-2026-12-25.json'))['instruments']}
syms=['BTCUSD','XRPUSD','ADAUSD']
idx={'BTCUSD':1,'XRPUSD':6,'ADAUSD':13}
def merged(s): return list(heapq.merge(ev[s.lower()],evc[s.lower().replace('usd','usdt')],key=lambda e:e[0]))
mine=[]
orig=Pair.decide
def decide(self,now):
    b=self.budget.spent; orig(self,now)
    if self.budget.spent>b: mine.append((now//1000,idx[self.sym],self.budget.spent-b))
Pair.decide=decide
run({s:(inst[s],merged(s)) for s in syms},L=500_000_000)
eng=[]
for l in open('dbg_sp.log'):
    if l.startswith('SPEND'):
        _,i,n,sd=l.split(); eng.append((int(n),int(i)))
mf=[]
for t,i,c in mine: mf+= [(t,i)]*c
print(len(eng),len(mf))
for k,(a,b) in enumerate(zip(eng,mf)):
    if a!=b: print('first diff at',k); print('eng',eng[k-2:k+3]); print('mine',mf[k-2:k+3]); break
