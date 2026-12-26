import sys,glob,json
sys.path.insert(0,'/private/tmp/claude-501/s/572684794412/scratchpad/work/sq-quant-2/python')
from sortaquant import replay_files
cfg=json.loads(sys.argv[1]); out=sys.argv[2]
d='/private/tmp/claude-501/s/572684794412/scratchpad/tape'
us=sorted(glob.glob(d+'/binance_us/20261226/0[0-2]-*.gz')); com=sorted(glob.glob(d+'/binance_com/20261226/0[0-2]-*.gz'))
cfg.setdefault('pairs',[])
open(out,'w').write(replay_files(json.dumps(cfg),'q2',us,com))
