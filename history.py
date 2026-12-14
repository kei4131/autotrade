"""C2 historical studies. Runs in a private process, one frozen job per invocation."""
import sys,os,time,json,math,datetime as dt,dataclasses,shutil,hashlib
from pathlib import Path
if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from workspace2 import *
from web import binance_spot as spot,binance_feed as futures
from sim import llm,data
from sim.ai_decider import AIDecider
from sim.engine import EpisodeRunner
from accounting import Book
from ledger import sha,amount
from types import SimpleNamespace

def date(s):
    return int(dt.datetime.strptime(s,'%Y-%m-%d').replace(tzinfo=dt.timezone.utc).timestamp())

def prepare(b,compare):
    channel=b['source']
    sym=b['symbol'].strip().upper()
    tf=b['interval']
    valid(channel in ('binance','binance_spot') and re.fullmatch('[A-Z0-9]{3,20}',sym) and tf in C.TF_PAIR,'检查市场及周期')
    start,end=date(b['start']),date(b['end'])
    step=C.TF_SECONDS[tf]
    count=int(b['count'])
    valid(0<start<end<=time.time() and 1<=count<=1000 and count<=(end-start)//step<=150000,'选择已经结束的 UTC 区间，最多 15 万根、1000 局')
    src=b.get('library')
    snap=snapshot(src) if src else None
    valid(not snap or horizon(snap)<start-step,'初始库含该时段或更晚才可见的经验，请使用空库或更早的快照')
    valid(llm.ready(),'请先到模型设置保存服务和本次密钥')
    cfg=dict(llm._settings)
    cap=int(b['calls'])
    money=float(b['money'])
    valid(1<=cap<=1000000 and 0<=money<1e9,'调用上限应大于零，费用上限不得为负')
    valid(not money or min(cfg['input_price'],cfg['output_price'])>0,'启用费用上限前请设置输入与输出单价')
    funds=[str(b[k]) for k in ['initial','fee','slip']]
    valid(1<=amount(funds[0])<=10**12 and all(0<=amount(x)<=1000 for x in funds[1:]),'资金或成本无效')
    key=uid()
    models={}
    for mode in ('ABC' if compare else 'T'):
        name=b.get('models',{}).get(mode,'').strip() or cfg['model']
        valid(len(name)<=160 and llm._key not in name,'请核对模型名称')
        models[mode]=name
    job=dict(id=key,created=time.time(),name=title(b['name']),source=channel,symbol=sym,interval=tf,
             start=start,end=end,count=count,params=cfg,cap=cap,money=money,funds=funds,source_lib=src,
             groups=[],calls=0,cost=0.,tokens=0,reserved=0.,status='待启动',error='',bar=0,
             rules={k:getattr(C,k) for k in ('ATR_MULT','MIN_TP1_ATR','CARDS_PER_SIDE')})
    for mode,model in models.items():
        use=mode!='A' and (mode!='T' or b.get('retrieve',True))
        learn=mode=='C' or (mode=='T' and b.get('learn',True))
        opts=dict(learn=learn,retrieve=use,frozen=not learn,seed=b.get('seed',True),owner=key)
        label=job['name'][:42]+' · '+mode+' '+key[:5]
        lib=clone(snap,label,**opts) if snap and mode!='A' else library(label,**opts)
        job['groups'].append(dict(mode=mode,model=model,library=lib,n=0,cursor=start,results=[]))
    write(JOBS/key/'info.json',job)
    return job

def prices(source,symbol,tf,start,end,check=lambda:None):
    """Fetch closed UTC bars in blocks. Reject partial, duplicate or invalid blocks."""
    step=C.TF_SECONDS[tf]
    valid(start%step==end%step==0 and end<=time.time(),'时间范围必须对齐已收盘周期')
    out=[]
    for t in range(start,end,step*900):
        check()
        until=min(end,t+900*step)
        file=CACHE/f'{source}_{symbol}_{tf}_{t}_{until}.json'
        saved=read(file)
        if saved:
            raw=saved['rows']
            valid(sha(raw)==saved['sha'],'缓存摘要错误')
        else:
            get,route=(spot._get,'/api/v3/klines') if source=='binance_spot' else (futures._get,'/fapi/v1/klines')
            raw=get(route,dict(symbol=symbol,interval=tf,startTime=t*1000,endTime=until*1000-1,limit=(until-t)//step))
        valid(len(raw)==(until-t)//step,'行情有缺口或上市前预热数据不足')
        for i,k in enumerate(raw):
            op,high,low,close,v=map(float,k[1:6])
            valid(int(k[0])==(t+i*step)*1000 and int(k[6])==int(k[0])+step*1000-1 and
                  0<low<=min(op,close)<=max(op,close)<=high<math.inf and 0<=v<math.inf,
                  'K 线时序或 OHLCV 异常')
        if not saved: write(file,dict(rows=raw,sha=sha(raw)))
        out.extend(raw)
    frame,_=futures.decode_klines(out,len(out))
    return futures.add_indicators(frame,tf),sha(out)

class Halt(BaseException):
    pass

class Study:
    def __init__(self,key):
        self.base=path(JOBS,key)
        self.job=meta(JOBS,key)
        self.files=self.base/'info.json'
        self.native=llm.chat
        self.pending=''
        self.last=0
    def publish(self,**changes):
        self.job.update(changes,updated=time.time())
        write(self.files,self.job)
    def check(self):
        cmd=read(self.base/'cmd.json','')
        if cmd in ('暂停','中止'):
            raise Halt('已'+cmd)
    def record(self,entry):
        self.book.event('model',entry)
    def request(self,system,user,**opts):
        self.check()
        j=self.job
        self.idx+=1
        fp=sha([system,user,self.g['model'],opts.get('purpose','decision')])
        cached=self.epdir/('reply-%05d.json'%self.idx)
        x=read(cached)
        if x:
            valid(x['hash']==fp,'恢复输入不一致，停止重放')
            return x['text'],x['usage']
        if j['calls']>=j['cap']:
            raise Halt('调用预算已尽')
        limit=opts.get('max_tokens') or 4096
        price=j['params']
        reserve=((len(system.encode())+len(user.encode())+256)*price['input_price']+limit*price['output_price'])/1e6
        if j['money']:
            if j['cost']+j['reserved']+reserve>j['money']:
                raise Halt('费用预算不足')
            opts['max_tokens']=limit
        self.publish(calls=j['calls']+1,reserved=j['reserved']+reserve,status='请求模型')
        try:
            text,u=self.native(system,user,**opts)
        except Exception:
            raise Halt('模型请求失败')
        a,b=u['prompt_tokens'],u['completion_tokens']
        write(cached,dict(hash=fp,text=text,usage=u))
        self.publish(tokens=j['tokens']+a+b,cost=j['cost']+(a*price['input_price']+b*price['output_price'])/1e6,
                     reserved=max(0.,j['reserved']-(reserve if a+b else 0)),status='训练中')
        if j['money'] and (not a+b or j['cost']>j['money']):
            raise Halt('用量待核')
        return text,u
    def load(self):
        j=self.job
        tf=j['interval']
        high=C.set_timeframe(tf)
        step=C.BASE_TF_SEC
        big=C.HIGH_TF_SEC
        lo=j['start']-step*C.WARMUP_BARS
        self.publish(status='下载并校验主周期')
        df,h=prices(j['source'],j['symbol'],tf,lo,j['end'],self.check)
        self.publish(status='下载并校验大周期')
        h1,h2=prices(j['source'],j['symbol'],high,lo//big*big-105*big,j['end']//big*big,self.check)
        data.H1_PROVIDER=lambda t,n:h1[h1.time+big<=t].tail(n or len(h1)).reset_index(drop=True)
        valid(j.get('hash',h+h2)==h+h2,'恢复行情发生变化')
        self.df=df
        self.publish(hash=h+h2,status='训练中',bars=len(df)-C.WARMUP_BARS)
    def episode(self,g):
        j=self.job
        self.g=g
        mode=g['mode']
        name=f"{j['id']}_{mode}_{g['n']:05d}"
        self.epdir=self.base/name
        self.idx=0
        self.publish(group=mode,status='训练中',bar=g['cursor'])
        llm._settings=dict(j['params'],model=g['model'],limit=0)
        bind(g['library'])
        self.book=self.books[mode]
        cards.audit=lambda d:audit(g['library'],dict(source='历史',episode=name,**d) if d['action']!='add' else
                                  dict(source='历史',episode=name,action='add',ids=[c['card_id'] for c in d['cards']]))
        market=SimpleNamespace(source=j['source'],symbol=j['symbol'],interval=j['interval'],tf_sec=C.BASE_TF_SEC)
        i=C.WARMUP_BARS+(g['cursor']-j['start'])//market.tf_sec
        df=self.df
        def provider(cycle,around_time=None,market_context=None):
            return cards.pick_cards_text(cycle,around_time,dict(source=market.source,symbol=market.symbol,interval=market.interval))
        ai=AIDecider(card_provider=provider,around_time=int(df.time.iloc[i-1]))
        r=EpisodeRunner(ai,name,use_ticks=False)
        completed=read(self.epdir/'settled.json')
        if not completed:
            r.begin(df.iloc[:i],i-1)
            while i<len(df) and not r.done:
                self.check()
                if time.monotonic()-self.last>1:
                    self.publish(bar=int(df.time.iloc[i]))
                    self.last=time.monotonic()
                r.feed(df.iloc[:i+1],i)
                if i==len(df)-1 and not r.done:
                    r.finish_data_end()
                self.book.update(market,r,df.iloc[i],'history')
                i+=1
            if r.ep is None:
                r._make_ep(i-1,int(df.time.iloc[i-1]),float(df.atr.iloc[i-1]))
                r._finish('区间结束未开局')
            d=dataclasses.asdict(r.ep)
            completed=dict(ep=d,next=i,calls=self.idx)
            write(self.epdir/'settled.json',completed)
        self.idx=completed['calls']
        i=completed['next']
        d=completed['ep']
        new=cards.extract_cards_from_episode(d,df.iloc[:i])
        end=int(df.time.iloc[i-1])+market.tf_sec
        for card in new:
            card.update(source=market.source,symbol=market.symbol,interval=market.interval,origin='历史',job=j['id'],group=mode)
            card['meta']['visible']=end
        self.check()
        if cards.learn_enabled:
            self.publish(status='生成经验卡')
            cards.save_cards(new)
            for cycle in set(c['cycle'] for c in new):
                cards.maybe_compress(cycle)
        g['results'].append(dict(id=name,start=g['cursor'],end=end,R=d['result_R'],outcome=d['outcome'],
                                 cards=len(new) if cards.learn_enabled else 0))
        g.update(cursor=end,n=g['n']+1,summary=self.book.summary())
        self.publish(status='训练中')
    def run(self,key):
        self.books={}
        j=self.job
        try:
            llm._key=key
            llm.chat=self.request
            llm.record=self.record
            for k,v in j['rules'].items(): setattr(C,k,v)
            self.check()
            self.load()
            for g in j['groups']:
                b=Book(self.base/g['mode'])
                if not b.j: b.setup(*j['funds'])
                self.books[g['mode']]=b
            while True:
                self.check()
                todo=[g for g in j['groups'] if g['n']<j['count'] and g['cursor']<j['end']]
                if not todo: break
                self.episode(min(todo,key=lambda g:g['n']))
            self.publish(status='已完成' if all(g['n']==j['count'] for g in j['groups']) else '数据用尽')
        except Halt as exc:
            self.publish(status=str(exc))
        except Exception as exc:
            msg=str(exc) if type(exc) is ValueError and any(c>='一' for c in str(exc)) else type(exc).__name__
            self.publish(status='异常暂停',error=msg[:140])
        finally:
            for b in self.books.values():
                if b.j: b.j.close()
            llm._key=''
            llm.chat=self.native

if __name__=='__main__':
    Study(sys.argv[1]).run(json.loads(sys.stdin.readline()))
