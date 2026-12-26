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
for sym in syms:
    em=[(f['t_us'],f['side'][0].upper(),P(f['price']),P(f['qty']),f['kind']) for f in eng['fills'] if f['pair']==sym]
    mm=[(f[0]//1000,f[1],f[2],f[3],f[4]) for f in ps[sym].fills]
    from collections import defaultdict
    idx=defaultdict(list)
    for k,f in enumerate(mm): idx[(f[1],f[2],f[4])].append(k)
    used=set(); only_e=[]
    for f in em:
        hit=None
        for k in idx[(f[1],f[2],f[4])]:
            if k in used: continue
            if abs(mm[k][0]-f[0])<=2000 and mm[k][3]==f[3]: hit=k;break
        if hit is None: only_e.append(f)
        else: used.add(hit)
    only_m=[f for k,f in enumerate(mm) if k not in used]
    print(sym,'engine',len(em),'mine',len(mm),'matched',len(used),'only engine',len(only_e),'only mine',len(only_m))
    allx=sorted([('E',)+f for f in only_e]+[('M',)+f for f in only_m],key=lambda x:x[1])
    json.dump(allx,open(f'diff2_{sym}.json','w'))
    for x in allx[:6]: print('  ',x)
