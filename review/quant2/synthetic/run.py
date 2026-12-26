import sys,json
sys.path.insert(0,'/private/tmp/claude-501/s/572684794412/scratchpad/work/sq-quant-2/python')
from sortaquant import replay_files
f=sys.argv[1]; cfg=json.loads(sys.argv[2])
cfg.setdefault('pairs',['BTCUSD'])
e=json.loads(replay_files(json.dumps(cfg),'q2',[f],[]))
for x in e['fills']: print(round((x['t_us']-1798300000e6)/1e6,3),x['side'],x['kind'],x['price'],x['qty'],'pos',x['position_after'],'fee',x['fee_quote'])
print(e['pairs'][0])
for m in e['minutes']: print(m['pair'],(m['minute_us']-1798300000e6)/1e6,m['bid_quote_us'],m['ask_quote_us'],m['stale_us'],m['orders_sent'],m['reason'],m['position_end'])
print(e['feed'][0])
