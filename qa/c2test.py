import uuid
token=uuid.uuid4().hex
from history import *
from mock import fake,candles
from web import lab
from unittest.mock import patch
import socket
def block(*a,**k):raise AssertionError('unexpected socket')
socket.socket.connect=block
fake()
llm.set_overrides(base='https://unit.invalid/v1',model='unit',key=token,input_price=1,output_price=2)
b=dict(source='binance_spot',symbol='BTCUSDT',interval='15m',start='2024-01-01',end='2024-01-02',count=2,
       calls=100,money=0,initial='12000',fee='10',slip='2',name='研究',seed=True)
def run(j):
    s=Study(j['id'])
    s.run(token)
    llm._key=token
    return s.job
j=prepare(b,True)
j=run(j)
print(j['status'],j['error'],j['calls'])
for g in j['groups']:
 print(g['mode'],g['n'],g['results'],len(rows(g['library'])))
assert j['status']=='已完成'
assert [len(rows(g['library']))>0 for g in j['groups']]==[False,False,True]
assert len(set(g['summary']['net'] for g in j['groups']))==1
for g in j['groups']:
 a=lab.account(j['id']+':'+g['mode'])
 assert len(a['history'])>=2 and len(a['rvals'])==2
assert j['tokens']==j['calls']*18 and abs(j['cost']-j['calls']*.000026)<1e-10
print('ABC, fee, stats OK')
lib=g['library']
try: prepare(dict(b,library=lib),False)
except ValueError:pass
else:raise AssertionError('time gate')
bak=snapshot(lib)
other=clone(bak,'副本')
assert rows(other)==rows(lib)
bind(other)
c=rows(other)[0]
assert not cards.pick_cards(c['cycle'],c['meta']['visible'])
assert cards.pick_cards(c['cycle'],c['meta']['visible']+1)
cards.retrieve_enabled=False
assert not cards.pick_cards(c['cycle'])
cards.learn_enabled=False
cards.save_cards([dict(c,card_id='blocked')])
assert len(rows(other))==len(rows(lib))
print('time, freeze, copy, switches OK')
with patch.object(spot,'_get',side_effect=AssertionError('cache miss')):
 j=prepare(b,False)
 org=llm.httpx.Client.post
 def pause(*a,**k):
    write(JOBS/j['id']/'cmd.json','暂停')
    return org(*a,**k)
 with patch.object(llm.httpx.Client,'post',pause):j=run(j)
 assert j['status']=='已暂停' and j['calls']==1
 write(JOBS/j['id']/'cmd.json','')
 j=run(j)
 print(j['status'],j['error'],j['calls'])
 assert j['status']=='已完成' and j['calls']*3==meta(JOBS,bak['info']['owner'])['calls']
print('cache, resume OK')
j=run(prepare(dict(b,calls=1),False))
assert j['status']=='调用预算已尽' and j['calls']==1
j=run(prepare(dict(b,money=.00001),False))
assert j['status']=='费用预算不足' and not j['calls']
print('caps OK')
