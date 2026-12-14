"""C1 cost shadow of observable simulator transitions, never a broker."""
from decimal import Decimal as D
import dataclasses
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from ledger import BASE,Journal,pack,sha,value,require

def now():
    return time.time_ns()//1000000

def apply_shadow(s,c,d,out):
    # One event and all legs in a single journal transaction.
    p=c['parameters']
    account=s.setdefault('stats',dict(n=0,wins=0,losses=0,gain='0',loss='0',missing=0,half=False))
    q=D(s['qty'])
    def fill(delta,price,role):
        nonlocal q
        ref=D(str(price))
        require(ref>0 and delta!=0)
        px=ref*(1+(1 if delta>0 else -1)*D(p['slip'])/10000)
        fee=abs(delta)*px*D(c['fee_bps'])/10000
        pnl=-delta*(px-D(s['avg'])) if q else D(0)
        if not q:
            s['avg']=str(px)
        slip=delta*(px-ref)
        q+=delta
        s.update(qty=str(q),cash=str(D(s['cash'])+pnl-fee),fees=str(D(s['fees'])+fee),
                 slippage=str(D(s['slippage'])+slip),realized=str(D(s['realized'])+pnl))
        if not q:
            s['avg']='0'
        out.append(dict(leg=role,qty=str(delta),reference=str(ref),price=str(px),fee=str(fee),slippage=str(slip)))
    s['mark']=str(d['mark'])
    require(D(s['mark'])>0)
    if q:
        require(account['episode']==d['episode'] and account['market']==d['market'])
        for row in d['rates']:
            pay=q*D(row['mark'])*D(row['rate'])
            s['cash']=str(D(s['cash'])-pay)
            s['funding']=str(D(s['funding'])+pay)
            out.append(dict(settlement=row['time'],payment=str(pay)))
        if d['unknown']:
            account['missing']+=1
    pos=d['position']
    if pos and not q:
        require(D(s['cash'])>0)
        account.update(episode=d['episode'],market=d['market'],start=s['cash'],half=False)
        size=D(s['cash'])*D(p['fraction'])/D(str(pos['entry']))
        fill(size if pos['side']=='buy' else -size,pos['entry'],'entry')
        value(s,c)
    if q and pos and pos['half_closed'] and not account['half']:
        fill(-q/2,pos['tp1'],'tp1')
        account['half']=True
        value(s,c)
    if q and d['done']:
        fill(-q,d['exit'],'exit')
        net=D(s['cash'])-D(account['start'])
        account['n']+=1
        if net>0:
            account['wins']+=1
            account['gain']=str(D(account['gain'])+net)
        elif net<0:
            account['losses']+=1
            account['loss']=str(D(account['loss'])-net)
        out.append(dict(trade_net=str(net)))
    account.update(last=d['asof'],pending=d['pending'] if not d['done'] else None)
    if d['pending'] and d['done']:
        out.append(dict(status='unfilled'))
    if d['R'] is not None:
        account['last_R']=d['R']

class Book:
    def __init__(self,root):
        self.root=Path(root)
        self.path=self.root/'paper.sqlite'
        self.lock=threading.RLock()
        self.j=None
        if self.path.exists():
            with sqlite3.connect(self.path) as db:
                cfg=json.loads(db.execute('select data from frozen').fetchone()[0])
            db.close()
            anchor=json.loads((self.root/'anchor.json').read_text())
            self.j=Journal(self.path,cfg,anchor=anchor,mirror=True)
            self.event('recovery',dict(prior=self.j.head))

    def setup(self,initial='10000',fee='10',slip='2'):
        with self.lock:
            if self.j:
                raise ValueError('账户已锁定')
            if not (1<=D(initial)<=10**12 and 0<=D(fee)<=1000 and 0<=D(slip)<=1000):
                raise ValueError('账户参数超出范围')
            self.root.mkdir(parents=True,exist_ok=True)
            cfg=dict(run=uuid.uuid4().hex,account='paper',market='single-active',kind='linear',
                     start=now(),initial=str(initial),fee_bps=str(fee),delay=0,max_age=60000,
                     participation='1',step='0.00000001',tick='0.00000001',base=BASE,build='AutoTrade-C3',
                     parameters=dict(fraction='0.1',slip=str(slip)),model='per-request')
            from ledger import initial as validate,amount
            validate(cfg)
            amount(str(slip))
            self.j=Journal(self.path,cfg,create=True,mirror=True)
            self.anchor()

    def anchor(self):
        tmp=self.root/'anchor.tmp'
        tmp.write_text(pack([self.j.i,self.j.head]))
        tmp.replace(self.root/'anchor.json')

    def event(self,k,d,uid=None):
        with self.lock:
            if not self.j:
                self.setup()
            t=max(now(),self.j.state['time'])
            if uid and self.j.db.execute('select 1 from events where id=?',(uid,)).fetchone():
                return
            self.j.append(uid or uuid.uuid4().hex,k,t,json.loads(json.dumps(d,default=lambda v:v.item())))
            self.anchor()

    def update(self,engine,runner,bar,tag):
        ep=runner.ep
        if not ep:
            return
        market=[engine.source,engine.symbol,engine.interval]
        uid=sha([market,ep.episode_id,int(bar['time']),tag,len(ep.steps),runner.done])
        with self.lock:
            if not self.j:
                self.setup()
            if self.j.db.execute('select 1 from events where id=?',(uid,)).fetchone():
                return
            s=self.j.state
        stamp=(int(bar['time'])+engine.tf_sec)*1000
        if tag=='switch':
            stamp=now()
        rates=[]
        unknown=False
        if D(s['qty']) and market[0]=='binance' and stamp>s['stats']['last']:
            from web import binance_feed
            try:
                rows=binance_feed._get('/fapi/v1/fundingRate',dict(symbol=market[1],
                     startTime=s['stats']['last']+1,endTime=stamp,limit=1000))
                if len(rows)>=1000:
                    raise ValueError()
                for row in rows:
                    t=int(row['fundingTime'])
                    if s['stats']['last']<t<=stamp:
                        mark=D(row['markPrice'])
                        if not (mark>0 and D(row['fundingRate']).is_finite()):
                            raise ValueError()
                        rates.append(dict(time=t,rate=row['fundingRate'],mark=str(mark)))
            except Exception:
                unknown=True
        steps=ep.steps
        latest=steps[-1] if steps else {}
        exit_px=(latest.get('extra') or {}).get('exit',float(bar['close']))
        state=dataclasses.asdict(runner.state)
        self.event('shadow',dict(market=market,episode=ep.episode_id,asof=stamp,
            mark=float(bar['close']),rates=rates,unknown=unknown,position=state['position'],
            pending=state['pending'],done=runner.done,exit=exit_px,reason=ep.outcome,
            R=ep.result_R,tag=tag,step=latest if latest.get('t')==int(bar['time']) else {},
            bar_time=int(bar['time'])),uid)

    def summary(self):
        with self.lock:
            if not self.j:
                return dict(active=False)
            s=self.j.state
            cfg=json.loads(self.j.config)
            a=s.get('stats',{})
            w,l=a.get('wins',0),a.get('losses',0)
            return dict(active=True,initial=cfg['initial'],fee=cfg['fee_bps'],slip=cfg['parameters']['slip'],
               **{k:s[k] for k in ('net','equity','qty','fees','slippage','funding','max_dd')},
               stats=a,seq=self.j.i,return_pct=float(D(s['net'])/D(cfg['initial'])*100),
               win_pct=100*w/a['n'] if a.get('n') else None,
               ratio=float(D(a['gain'])*l/(D(a['loss'])*w)) if w and l else None)
