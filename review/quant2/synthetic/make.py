import gzip, json, sys
def depth(r, bid, ask, bq='1.00000000', aq='1.00000000'):
    b=[[f"{bid-0.01*i:.8f}",bq] for i in range(5)]; a=[[f"{ask+0.01*i:.8f}",aq] for i in range(5)]
    return {"r":int(r*1e9),"m":{"stream":"btcusd@depth20@100ms","data":{"lastUpdateId":1,"bids":b,"asks":a}}}
def bbo(r,bid,ask,bq='1.00000000',aq='1.00000000'):
    return {"r":int(r*1e9),"m":{"stream":"btcusd@bookTicker","data":{"u":1,"s":"BTCUSD","b":f"{bid:.8f}","B":bq,"a":f"{ask:.8f}","A":aq}}}
tid=[100]
def trade(r,px,qty,buyer_is_maker,skip=0):
    tid[0]+=1+skip
    return {"r":int(r*1e9),"m":{"stream":"btcusd@trade","data":{"e":"trade","E":int(r*1e3),"s":"BTCUSD","t":tid[0],"p":f"{px:.8f}","q":f"{qty:.8f}","b":1,"a":2,"T":int(r*1e3),"m":buyer_is_maker,"M":True}}}
def gap(r,why): return {"r":int(r*1e9),"gap":why}
T0=1798300000.0
def write(name, lines):
    with gzip.open(name,'wt') as f:
        for l in lines: f.write(json.dumps(l,separators=(',',':'))+'\n')
# scenario A: fills to the cap, gap while holding, resume
A=[]
t=T0
for k in range(0,60): A.append(depth(t+k*0.1,50000.00,50000.10)); 
# t+6: two sell trades at the bid fill two buys (touch) -> $100
A.append(trade(T0+1.0,50000.00,0.0010,True)); 
A.append(trade(T0+1.5,50000.00,0.0010,True))
for k in range(0,20): A.append(depth(T0+6+k*0.1,50000.00,50000.10))
A.append(trade(T0+7.0,50000.00,0.0010,True))   # one more buy fill (position $50)
A.append(gap(T0+8.0,'reconnect'))
for k in range(0,40): A.append(depth(T0+9+k*0.1,50000.00,50000.10)) # feed back at t=9
A.sort(key=lambda l:l['r'])
write('syn/A.jsonl.gz',A)
# scenario B: hold $50 then end in gap, mid moved during the gap is unknown
B=[]
for k in range(0,60): B.append(depth(T0+k*0.1,50000.00,50000.10))
B.append(trade(T0+1.0,50000.00,0.0010,True))
B.append(gap(T0+6.5,'ws closed'))
B.sort(key=lambda l:l['r'])
write('syn/B.jsonl.gz',B)
