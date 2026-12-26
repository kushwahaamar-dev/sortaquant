import json, pickle, sys, heapq, collections
import mysim2
from mysim2 import *
ev,_=pickle.load(open('ev.pkl','rb')); evc=pickle.load(open('evcom.pkl','rb'))
inst={i['symbol']:i for i in json.load(open('/private/tmp/claude-501/s/572684794412/scratchpad/work/sq-quant-2/engine/data/instruments-2026-12-25.json'))['instruments']}
eng=json.load(open(sys.argv[1])); kw=eval(sys.argv[2]) if len(sys.argv)>2 else {}
syms=['BTCUSD','XRPUSD','ADAUSD']
def merged(s): return list(heapq.merge(ev[s.lower()],evc[s.lower().replace('usd','usdt')],key=lambda e:e[0]))
spent=collections.Counter()
orig=Pair.decide
def decide(self,now):
    before=self.budget.spent
    orig(self,now)
    if self.budget.spent>before: spent[(self.sym,now//(60*SEC))]+=self.budget.spent-before
Pair.decide=decide
ps,b=run({s:(inst[s],merged(s)) for s in syms},**kw)
em=collections.Counter()
for m in eng['minutes']:
    if m['pair'] in syms: em[(m['pair'],m['minute_us']//60_000_000)]+=m['orders_sent']
keys=sorted(set(em)|set(spent),key=lambda k:(k[1],k[0]))
n=0
for k in keys:
    if em[k]!=spent[k]:
        print('first minute differing',k,'engine',em[k],'mine',spent[k]); n+=1
        if n>=5: break
print('total engine',sum(em.values()),'mine',sum(spent.values()))
