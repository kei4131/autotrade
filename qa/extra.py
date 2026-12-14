import json
import sqlite3
from types import SimpleNamespace as Obj
from unittest.mock import patch
from pathlib import Path
from accounting import Book
from sim.engine import EpisodeState,Position
from web import binance_feed
from sim import cards,llm
import copy
from integration import test,post
import socket
with patch.object(llm.httpx.Client,'post',post),patch.object(socket.socket,'connect',side_effect=RuntimeError('offline')):
    test()
    from web import server
    server.book=Book("research")
    original=cards.load_cards('震荡区间')[0]
    cs=[dict(copy.deepcopy(original),card_id=str(i)) for i in range(44)]
    with patch.object(llm,'chat',return_value=(json.dumps({'keep':list(range(1,31))}),{})) as m:
        cards.save_cards(cs)
        assert m.called and len(cards.load_cards('震荡区间'))==30
        assert len(cards._load(cards._archive_file('震荡区间')))==15
    print('compression OK')
    e=Obj(source='binance',symbol='BTCUSDT',interval='1m',tf_sec=60)
    r=Obj(ep=Obj(episode_id='case',steps=[],outcome='',result_R=None),state=EpisodeState(position=Position('sell',100,110,90,80)),done=False)
    b=Book('fund')
    b.setup('10000','0','0')
    b.update(e,r,dict(time=0,close=100),'bar')
    with patch.object(binance_feed,'_get',return_value=[dict(fundingTime=90000,markPrice='100',fundingRate='0.001')]):
        b.update(e,r,dict(time=60,close=100),'bar')
        b.update(e,r,dict(time=60,close=100),'bar')
    assert float(b.summary()['funding'])==-1
    with patch.object(binance_feed,'_get',side_effect=ValueError()):
        r.done=True
        b.update(e,r,dict(time=120,close=105),'bar')
    assert float(b.summary()['equity'])==9951 and b.summary()['stats']['missing']==1
    print('funding / loss / duplicate OK')
