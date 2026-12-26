import gzip, json, sys
pairs=['btcusd','xrpusd','adausd','solusd','ethusd']
D='/private/tmp/claude-501/s/572684794412/scratchpad/tape/binance_us/20261226/'
st={p:dict(maxu=0,dep=0,stale=0,stale_diff=0,bb=0) for p in pairs}
last_bbo={p:None for p in pairs}
with gzip.open(D+'01-1798194149.jsonl.gz','rt') as fh:
    for line in fh:
        if not line.endswith('\n'): break
        for p in pairs:
            if '"stream":"'+p+'@' in line[:90]:
                d=json.loads(line); k=d['m']['stream'].split('@',1)[1]; x=d['m']['data']; s=st[p]
                if k=='bookTicker':
                    s['bb']+=1; s['maxu']=max(s['maxu'],x['u']); last_bbo[p]=(x['u'],x['b'],x['a'])
                elif k.startswith('depth20'):
                    s['dep']+=1
                    if x['lastUpdateId']<s['maxu']:
                        s['stale']+=1
                        lb=last_bbo[p]
                        if lb and (x['bids'][0][0]!=lb[1] or x['asks'][0][0]!=lb[2]): s['stale_diff']+=1
                break
for p,s in st.items(): print(p,s)
