import gzip, json, sys, pickle
syms=['btcusdt','xrpusdt','adausdt']; files=sys.argv[2:]
ev={s:[] for s in syms}
for f in files:
    with gzip.open(f,'rt') as fh:
        for line in fh:
            if not line.endswith('\n'): break
            for p in syms:
                if '"stream":"'+p+'@bookTicker' in line[:90]:
                    d=json.loads(line); x=d['m']['data']; ev[p].append((d['r'],'l',(x['b'],x['a']))); break
pickle.dump(ev,open(sys.argv[1],'wb'))
print({k:len(v) for k,v in ev.items()})
