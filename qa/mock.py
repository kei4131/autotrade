from sim import llm,config as C
import json
from web import binance_spot as spot
from types import SimpleNamespace as Obj
import datetime as dt,time
start=1704067200
def candles(route,p):
    step=C.TF_SECONDS[p['interval']]
    out=[]
    for t in range(p['startTime']//1000,p['endTime']//1000+1,step):
        i=((t-start)//step)%8
        h,l,v=(101,99,100)
        if step==900 and t>=start:
            if i==1:h,l,v=103,100,102
            if i==2:h,l,v=110,101,109
            if i==3:h,l,v=113,108,112
        out.append([1000*t,max(l,100),h,l,v,123,1000*(t+step)-1,10000,44,30,500])
    return out
def mock(self,url,**kw):
    assert url=='https://unit.invalid/v1/chat/completions'
    payload=kw['json']
    system=payload['messages'][0]['content']
    if 'upper' in system and 'place_stop' not in system:
        v=dict(upper=101,lower=90,cycle='震荡区间',skip=0)
    else:
        v=dict(action='place_stop',side='buy',entry=102,sl=96,tp1=108,tp2=112,cycle='震荡区间',upper=101,lower=90)
    time.sleep(.005)
    return Obj(status_code=200,json=lambda:dict(choices=[dict(message=dict(content=json.dumps(v)))],usage=dict(prompt_tokens=10,completion_tokens=8)))
def fake():
    spot._get=candles
    llm.httpx.Client.post=mock
