import gzip, json, sys, pickle
# usage: extract.py out.pkl pair1,pair2 file...
out=sys.argv[1]; pairs=[p.lower() for p in sys.argv[2].split(',')]; files=sys.argv[3:]
ev={p:[] for p in pairs}; gaps=[]
for f in files:
    with gzip.open(f,'rt') as fh:
        for line in fh:
            if not line.endswith('\n'): break
            if '"gap"' in line[:80]:
                d=json.loads(line); gaps.append((d['r'],d['gap'])); continue
            ok=None
            for p in pairs:
                if '"stream":"'+p+'@' in line[:90]:
                    ok=p;break
            if not ok: continue
            d=json.loads(line); m=d['m']; k=m['stream'].split('@',1)[1]; x=m['data']
            if k=='bookTicker': ev[ok].append((d['r'],'b',(x['b'],x['B'],x['a'],x['A'])))
            elif k=='trade': ev[ok].append((d['r'],'t',(x['t'],x['p'],x['q'],x['m'],x['T'])))
            elif k.startswith('depth20'): ev[ok].append((d['r'],'d',(x['bids'],x['asks'])))
pickle.dump((ev,gaps),open(out,'wb'))
for p in pairs: print(p,len(ev[p]))
print('gaps',len(gaps),gaps[:10])
