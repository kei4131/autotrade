"""Single-writer research journal. All amounts are decimal strings, UTC milliseconds."""
import csv
import hashlib
import json
import re
import sqlite3
import time
import uuid
from decimal import Decimal as D, localcontext
from pathlib import Path

BASE = 'e0e77cf0e5dd73d013dfba61a26d80399ae4a174'
ZERO = '0'*64

def require(ok):
    if not ok:
        raise ValueError('invalid journal transition or data')

def pack(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(',',':'))

def sha(x):
    return hashlib.sha256(pack(x).encode()).hexdigest()

def amount(x):
    require(isinstance(x,str) and re.fullmatch(r'-?[0-9]{1,16}(?:\.[0-9]{1,12})?',x))
    return D(x)

def ms(x):
    require(type(x) is int and 0<=x<10**15)
    return x

def initial(c):
    require(set(c)==set('run account market kind start initial fee_bps delay max_age participation step tick base build parameters model'.split()))
    require(c['base']==BASE and c['kind'] in ('spot','linear'))
    require(all(isinstance(c[k],str) and c[k] for k in ('run','account','market','build','model')))
    require(isinstance(c['parameters'],dict) and c['parameters'])
    require(amount(c['initial'])>0 and 0<=amount(c['fee_bps'])<=10000)
    require(0<amount(c['participation'])<=1 and amount(c['step'])>0 and amount(c['tick'])>0)
    ms(c['delay'])
    require(ms(c['max_age'])>0)
    return dict(time=ms(c['start']),cash=c['initial'],qty='0',avg='0',mark='0',
                equity=c['initial'],peak=c['initial'],drawdown='0',max_dd='0',
                realized='0',fees='0',funding='0',slippage='0',orders={},quote=None,
                cards={},paused=False,closed=False,last_funding=-1,needs_quote=True)

def match(s,c,e,out):
    d=e['data']
    t=e['at']
    source=ms(d['source'])
    require(source<=t and t-source<=c['max_age'])
    old=s['quote']
    require(ms(d['seq'])>0 and (old is None or
            (source>=old['source'] and d['seq']==old['seq']+1)))
    bid,ask,mark=[amount(d[k]) for k in ('bid','ask','mark')]
    require(0<bid<=ask and mark>0 and bid%amount(c['tick'])==ask%amount(c['tick'])==0)
    s.update(mark=str(mark),needs_quote=False,quote=dict(d,id=e['id'],at=t))
    depth={k:amount(d[k+'_size'])*amount(c['participation']) for k in ('bid','ask')}
    require(min(depth.values())>=0)
    for oid,o in sorted(list(s['orders'].items()),key=lambda item:(item[1]['priority'],item[0])):
        if t>=o['expires']:
            out.append(dict(order=oid,status='expired',remaining=o['left']))
            del s['orders'][oid]
            continue
        if min(source,t)<=o['eligible']:
            continue
        sign=1 if o['side']=='buy' else -1
        px=ask if sign==1 else bid
        book='ask' if sign==1 else 'bid'
        if o['type']=='stop':
            if sign*(px-D(o['price']))>=0:
                o.update(type='market',eligible=t+c['delay'])
                out.append(dict(order=oid,status='triggered'))
            continue
        # Conservative taker-only limit. No resting queue priority is inferred.
        if o['type']=='limit' and sign*(px-D(o['price']))>=0:
            continue
        step=amount(c['step'])
        size=(min(D(o['left']),depth[book])//step)*step
        if not size:
            continue
        delta=size*sign
        fee=size*px*amount(c['fee_bps'])/10000
        q,avg,cash=D(s['qty']),D(s['avg']),D(s['cash'])
        new=q+delta
        pnl=(px-avg)*min(abs(q),size)*(1 if q>0 else -1) if q*delta<0 else D(0)
        cash+=(-delta*px if c['kind']=='spot' else pnl)-fee
        if q*new<=0:
            next_avg=px if new else D(0)
        elif q*delta>0:
            next_avg=(q*avg+delta*px)/new
        else:
            next_avg=avg
        if ((c['kind']=='spot' and (new<0 or cash<0)) or
            (c['kind']=='linear' and (q*new<0 or abs(new)>abs(q)) and abs(new)*px>cash+new*(px-next_avg))):
            out.append(dict(order=oid,status='risk_reject',remaining=o['left']))
            del s['orders'][oid]
            continue
        avg=next_avg
        slip=delta*(px-D(o['mid']))
        depth[book]-=size
        o['left']=str(D(o['left'])-size)
        s.update(qty=str(new),avg=str(avg),cash=str(cash),fees=str(D(s['fees'])+fee),
                 realized=str(D(s['realized'])+pnl),slippage=str(D(s['slippage'])+slip))
        status='partial' if D(o['left']) else 'filled'
        out.append(dict(order=oid,fill=[oid,e['id']],status=status,price=str(px),
                        qty=str(delta),fee=str(fee),slippage=str(slip),remaining=o['left']))
        if status=='filled':
            del s['orders'][oid]
        value(s,c)
        if s['paused']:
            break

def value(s,c):
    q,m=D(s['qty']),D(s['mark'])
    unreal=q*(m-D(s['avg']))
    equity=D(s['cash'])+(q*m if c['kind']=='spot' else unreal)
    high=max(D(s['peak']),equity)
    dd=1-equity/high
    s.update(equity=str(equity),net=str(equity-D(c['initial'])),peak=str(high),
             drawdown=str(dd),max_dd=str(max(dd,D(s['max_dd']))),unrealized=str(unreal),
             exposure=str(q*m),gross=str(abs(q*m)))
    if equity<=0 or (c['kind']=='linear' and abs(q*m)>equity):
        s['paused']=True

def apply(s,c,e,index):
    t,k,d=ms(e['at']),e['kind'],e['data']
    require(not s['closed'] and t>=s['time'] and isinstance(d,dict))
    out=[]
    if k=='shadow':
        from accounting import apply_shadow
        apply_shadow(s,c,d,out)
    elif k=='quote':
        require(not s['paused'])
        match(s,c,e,out)
    elif k=='order':
        q=s['quote']
        require(not s['paused'] and not s['needs_quote'] and q and d['input']==q['id'])
        require(q['at']<=ms(d['generated'])<=t and t-q['source']<=c['max_age'])
        require(d['side'] in ('buy','sell') and d['type'] in ('market','limit','stop'))
        require(amount(d['qty'])>0 and amount(d['qty'])%amount(c['step'])==0)
        require(d['raw'] and ms(d['expires'])>t+c['delay'])
        if d['type']!='market':
            require(amount(d['price'])>0 and amount(d['price'])%amount(c['tick'])==0)
        s['orders'][e['id']]=dict(d,eligible=t+c['delay'],priority=index,left=d['qty'],
                                  mid=str((amount(q['ask'])+amount(q['bid']))/2))
    elif k=='cancel':
        o=s['orders'].pop(d['order'])
        out.append(dict(order=d['order'],status=k,remaining=o['left']))
    elif k=='funding':
        require(c['kind']=='linear' and not s['paused'] and not s['needs_quote'])
        require(t==ms(d['settlement']) and t>s['last_funding'] and t-s['quote']['source']<=c['max_age'])
        pay=D(s['qty'])*D(s['mark'])*amount(d['rate'])
        s.update(last_funding=t,funding=str(D(s['funding'])+pay),cash=str(D(s['cash'])-pay))
        out.append(dict(payment=str(pay)))
    elif k=='card':
        op=d['operation']
        cards=s['cards']
        if op=='retrieve':
            require(set(d['selected'])<=set(d['candidates'])<=set(cards))
            out.append(dict(selected={key:cards[key] for key in d['selected']}))
        else:
            key=d['card_id']
            require(op in ('add','replace','drop','restore') and d['reason'])
            require(d['before']==cards.get(key) and (key in cards)==(op in ('replace','drop')))
            if op=='drop':
                del cards[key]
            else:
                require(isinstance(d['content'],dict))
                cards[key]=sha(d['content'])
            out.append(dict(card_id=key,after=cards.get(key)))
    elif k=='software':
        amount(d['R'])
        if 'turnover' in d:
            out.append(dict(diagnostic=str(amount(d['gross'])-amount(d['turnover'])*amount(c['fee_bps'])/10000-amount(d['funding']))))
    elif k in ('gap','failure','interrupt','change'):
        s['paused']=True
        if k=='change':
            s['closed']=True
    elif k=='resume':
        require(s['paused'] and not s['orders'] and not D(s['qty']) and d['reason'])
        s.update(paused=False,needs_quote=True,quote=None)
    elif k=='stop':
        for oid,o in s['orders'].items():
            out.append(dict(order=oid,status='unfilled_at_stop',remaining=o['left']))
        s['closed']=True
    else:
        require(k in ('model','signal','reject','heartbeat','start','recovery','evolution','unfilled'))
    s['time']=t
    value(s,c)
    return out

class Journal:
    def __init__(self,path,config,*,create=False,anchor=None,mirror=False):
        self.boot=uuid.uuid4().hex
        self.config=pack(config)
        self._state=initial(config)
        self.i,self.head=0,sha(config)
        path=Path(path)
        if create:
            path.touch(exist_ok=False)
        else:
            require(anchor is not None and path.is_file())
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.execute('PRAGMA synchronous=FULL')
        if create:
            with self.db:
                self.db.execute('CREATE TABLE events(seq INTEGER PRIMARY KEY,id TEXT UNIQUE,body TEXT,hash TEXT)')
                self.db.execute('CREATE TABLE frozen(data TEXT)')
                self.db.execute('INSERT INTO frozen VALUES(?)',(self.config,))
                for tab in ('events','frozen'):
                    for op in ('UPDATE','DELETE'):
                        self.db.execute(f"CREATE TRIGGER guard{tab}{op} BEFORE {op} ON {tab} BEGIN SELECT RAISE(ABORT,'append only'); END")
            self.append('genesis','start',config['start'],{'manifest':self.head})
        else:
            self.verify(anchor)
            if not self._state["closed"] and not mirror:
                self.append(self.boot,'interrupt',self._state['time'],
                            dict(reason='reopened; continuity unverified',prior_head=self.head))

    @property
    def state(self):
        return json.loads(pack(self._state))

    def close(self):
        self.db.close()

    def project(self,e):
        s=json.loads(pack(self._state))
        with localcontext() as ctx:
            ctx.prec=64
            out=apply(s,json.loads(self.config),e,self.i+1)
        return s,out

    def verify(self,anchor):
        require(self.db.execute('SELECT * FROM frozen').fetchall()==[(self.config,)])
        found=False
        for n,uid,body,h in self.db.execute('SELECT * FROM events ORDER BY seq'):
            row=json.loads(body)
            e=row['event']
            require(n==self.i+1==row['seq'] and uid==e['id'] and row['prev']==self.head and sha(row)==h)
            s,out=self.project(e)
            require(s==row['state'] and out==row['results'])
            self._state,self.i,self.head=s,n,h
            found |= (n,h)==tuple(anchor)
        require(found)

    def append(self,uid,kind,at,data):
        require(type(uid) is str and 0<len(uid)<=128)
        e=json.loads(pack(dict(id=uid,kind=kind,at=at,data=data)))
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            require(self.db.execute('SELECT * FROM frozen').fetchall()==[(self.config,)])
            require(self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()==((self.i,self.head) if self.i else None))
            old=self.db.execute('SELECT body FROM events WHERE id=?',(uid,)).fetchone()
            if old:
                prev=json.loads(old[0])
                require(pack(prev['event'])==pack(e))
                return prev
            require(kind!='start' or self.i==0)
            s,out=self.project(e)
            row=dict(seq=self.i+1,event=e,prev=self.head,boot=self.boot,version=1,
                     committed=time.time_ns()//1000000,mono=time.monotonic_ns(),
                     payload_hash=sha(data),state=s,results=out)
            h=sha(row)
            self.db.execute('INSERT INTO events VALUES(?,?,?,?)',(self.i+1,uid,pack(row),h))
        self._state,self.head,self.i=json.loads(pack(s)),h,self.i+1
        return row

    def ingest(self,uid,kind,at,data):
        # For pre-sanitized observations. Malformed events must never disappear.
        try:
            return self.append(uid,kind,at,data)
        except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
            if not self._state["closed"]:
                bad=dict(uid=uid,kind=kind,at=at,data=data)
                try:
                    pack(bad)
                except (TypeError,ValueError):
                    bad={'unserializable':True}
                self.append('fault-'+uuid.uuid4().hex,'failure',self._state['time'],
                            dict(reason=type(exc).__name__,rejected=bad))
            raise

    def export(self,folder):
        require(self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()==(self.i,self.head))
        folder=Path(folder)
        folder.mkdir(exist_ok=False)
        (folder/'manifest.json').write_text(self.config,encoding='ascii')
        with (folder/'journal.jsonl').open('w',encoding='ascii') as f,(folder/'nav.csv').open('w',newline='') as g:
            w=csv.writer(g)
            keys='time cash qty fees funding slippage equity net max_dd'.split()
            w.writerow(['seq']+keys)
            for n,body,h in self.db.execute('SELECT seq,body,hash FROM events WHERE seq<=? ORDER BY seq',(self.i,)):
                row=json.loads(body)
                f.write(pack(dict(row,hash=h))+'\n')
                w.writerow([n]+[row['state'][k] for k in keys])
        (folder/'anchor.json').write_text(pack([self.i,self.head]))
        (folder/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(folder.iterdir())))
