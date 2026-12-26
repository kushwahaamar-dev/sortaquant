import json, pickle, sys
from mysim2 import *
ev,_=pickle.load(open('ev.pkl','rb'))
eng=json.load(open(sys.argv[1]))
kw=eval(sys.argv[2]) if len(sys.argv)>2 else {}
inst={i['symbol']:i for i in json.load(open('/private/tmp/claude-501/s/572684794412/scratchpad/work/sq-quant-2/engine/data/instruments-2026-12-25.json'))['instruments']}
syms=['BTCUSD','XRPUSD','ADAUSD']
evc=pickle.load(open('evcom.pkl','rb'))
import heapq
def merged(s):
    a=ev[s.lower()]; c=evc[s.lower().replace('usd','usdt')] if kw.pop('leader',True) else []
    return list(heapq.merge(a,c,key=lambda e:e[0]))
ps,b=run({s:(inst[s],merged(s)) for s in syms},**kw)
print('budget spent',b.spent,'refused',b.refused)
for s in syms:
    p=ps[s]; ef=[f for f in eng['fills'] if f['pair']==s]
    pr=[x for x in eng['pairs'] if x['symbol']==s][0]
    mk=[f for f in p.fills if f[4]=='maker']; uw=[f for f in p.fills if f[4]!='maker']
    net=(p.cash+p.closing())/(S*S)
    print(s,'engine maker',sum(f['kind']=='maker' for f in ef),'unw',sum(f['kind']!='maker' for f in ef),'net',pr['net_quote'],'| mine maker',len(mk),'unw',len(uw),'net',round(net,6))
