import importlib,json,time,sys,socket,os
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import pandas as pd
from fastapi.testclient import TestClient
from web import server as w
from sim import llm,cards
from accounting import Book
from web.binance_feed import add_indicators
for folder in ['web','microstructure','sim']:
    for file in Path(folder).glob('*.py'):
        importlib.import_module(folder+'.'+file.stem)
print("imports OK")
def frame(n,step):
    df=pd.DataFrame(dict(time=[1700000000+i*step for i in range(n)],open=100.,high=101.,low=99.,close=100.,tick_volume=123.))
    return add_indicators(df,'15m' if step==900 else '1h')
e=w.engine
e._activate_context()
e.m15=frame(250,900)
e.h1=frame(62,3600)
e.price=100.
e.orderflow_on=e.heat_ai_on=False
e.start=lambda:None
url='http://127.0.0.1:8777'
c=TestClient(w.app,base_url=url,headers={'Origin':url})
replies=['OK',dict(upper=101,lower=90,cycle='震荡区间',skip=0),dict(action='place_stop',side='buy',entry=102,sl=96,tp1=108,tp2=112,cycle='震荡区间')]
replies.append(dict(action="hold"))
key=__import__('uuid').uuid4().hex
original=llm.httpx.Client.post
def post(self,path,**kw):
    if self is c: return original(self,path,**kw)
    assert path=='https://unit.invalid/v1/chat/completions' and kw['headers']['Authorization']=='Bearer '+key
    v=replies.pop(0)
    return SimpleNamespace(status_code=200,json=lambda:dict(choices=[dict(message=dict(content=json.dumps(v,ensure_ascii=False)))],usage=dict(prompt_tokens=10,completion_tokens=8)))
def advance(h,l,p):
    old=e.m15
    df=frame(len(old)+1,900)
    df.iloc[:-1]=old
    df.loc[len(old),['high','low','close']]=h,l,p
    e.m15=df
    e.price=p
    e.queue.append(len(old))
    e._worker_step()
def test():
    for path in ['','api/config','api/state','api/bars','api/trace','api/heat','api/experience-cards','api/research','static/app.js','static/vendor/lightweight-charts.js','static/bg.js','static/style.css','static/logo.svg']:
        r=c.get('/'+path)
        assert r.status_code==200,(path,r.text[:80])
    assert c.post('/api/switch',json={'source':'mt5'}).json()['ok']==False
    assert c.post('/api/toggle',headers={'origin':'https://untrusted.invalid'}).status_code==403
    assert c.post('/api/research',json=dict(initial=12000,fee=10,slip=2)).json()['ok']
    model=dict(base='https://unit.invalid/v1',model='unit',key=key,limit=4,timeout=20,input_price=1,output_price=2)
    r=c.post('/api/config',json={'model':model})
    assert r.json()['ok'] and key not in r.text
    assert not c.post('/api/config',json={'model':dict(model,base='https://other.invalid',key='')}).json()['ok']
    assert c.post('/api/model/test').json()['ok']
    assert not c.post('/api/toggle').json()['paused']
    e._worker_step()
    assert e.runner.active
    advance(101,99,100)
    print('order',e.runner.state.pending)
    assert e.runner.state.pending
    advance(103,100,102)
    assert e.runner.state.position
    advance(110,101,109)
    assert e.runner.state.position.half_closed
    advance(113,108,112)
    assert e.runner.done
    print('R',e.runner.ep.result_R)
    e._finalize(e.runner)
    a=w.book.summary()
    print(a)
    assert a['stats']['wins']==1 and float(a['fees'])>0 and float(a['slippage'])>0
    assert not c.post('/api/model/test').json()['ok']
    pool=cards.load_cards('震荡区间')
    print('cards',len(pool))
    assert pool and cards.pick_cards('震荡区间')
    assert not replies
    w.book.j.close()
    a2=Book('research').summary()
    assert a['equity']==a2['equity']
    for p in Path('.').rglob('*'):
        if p.is_file() and p.suffix in ('.sqlite','.json','.jsonl','.log'):
            assert key.encode() not in p.read_bytes()
    print('E2E OK')
native_connect=socket.socket.connect
def loopback(sock,addr):
    if isinstance(addr,tuple) and addr[0] in ('127.0.0.1','::1'):return native_connect(sock,addr)
    raise RuntimeError('offline')
if __name__=='__main__':
    with patch.object(llm.httpx.Client,'post',post),patch.object(socket.socket,'connect',loopback):
        test()
