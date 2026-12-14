"""Research API: the trading engine remains the C1 single-market runner."""
import multiprocessing,sqlite3,contextlib
from fastapi import Request
from fastapi.responses import JSONResponse
from workspace2 import *
from sim import llm
from accounting import Book
from history import prepare

proc=None
running=''
end_states=('已完成','已中止','数据用尽')
phase=['',0]
meter=dict(success=0,busy=False,started=0,trade=None)

def record(book,x):
    meter['busy']=x['status']=='started'
    if meter['busy']: meter['started']=time.time()
    if x['status']=='ok': meter['success']=time.time()
    book.event('model',x)

def alive():
    return proc is not None and proc.is_alive()

def start(j):
    global proc,running
    valid(not alive(),'已有历史任务，暂停后再启动其他任务')
    valid(llm.ready() and j['params']['base']==llm._settings['base'],'请重新填写同一模型服务的 Key')
    valid(j['status'] not in end_states,'任务已结束')
    root=JOBS/j['id']
    write(root/'cmd.json','')
    j.update(status='准备数据',error='')
    write(root/'info.json',j)
    running=j['id']
    from worker import study
    proc=multiprocessing.get_context("spawn").Process(target=study,args=(running,llm._key),daemon=True)
    proc.start()

def halt(engine):
    engine.paused=True
    llm.stopped=True
    if alive(): write(JOBS/running/'cmd.json','暂停')

def stop_jobs():
    if alive():
        write(JOBS/running/'cmd.json','暂停')
        proc.join(20)
        if proc.is_alive():
            proc.terminate()
            proc.join()

def progress(engine):
    now=time.time()
    r=engine.runner
    p=r.state.position if r else None
    o=r.state.pending if r else None
    err=engine.error or getattr(engine,'ai_error','')
    reason=''
    if getattr(llm,'stopped',False): name,reason='已停止','保留模拟持仓与检查点，开始后恢复'
    elif err: name,reason='异常及恢复',err
    elif engine.paused: name,reason='等待启动','已暂停，配置模型后点击顶部 AI 继续'
    elif engine.m15 is None: name,reason='等待行情','正在读取已收盘主周期与大周期'
    elif engine.ai_task=='生成经验卡': name='生成经验卡'
    elif meter['busy']:
        name='正在请求 AI'
        reason='分析市场周期 · 划定交易区域' if not r or not r.plan else engine.ai_task
    elif r and r.done: name,reason='平仓结算',r.ep.outcome if r.ep else ''
    elif not r or not r.plan: name='分析市场周期 · 划定交易区域'
    elif p: name,reason='持仓管理','下一次管理随主周期收盘推进'
    elif o: name,reason='等待挂单成交',f'{o.kind} · {o.entry}'
    elif r.skip_left: name,reason='等待 K 线收盘',f'策略跳过，剩 {r.skip_left} 根'
    elif not r.engaged: name,reason='等待价格进入区域',r.plan.reason
    else:
        name='等待 K 线收盘'
        reason=next(((s.get('decision') or {}).get('reason') for s in reversed(r.ep.steps) if (s.get('decision') or {}).get('reason')),'尚无有效挂单') if r.ep else '尚无有效挂单'
    if name!=phase[0]: phase[:]=[name,meter['started'] if name=='正在请求 AI' else now]
    return dict(phase=name,seconds=max(0,int(now-phase[1])),reason=reason,success=meter['success'],
                trade=engine.history[-1] if engine.history else None,paused=engine.paused)

def account(key):
    if ':' in key:
        job,g=key.split(':')
        j=meta(JOBS,job)
        valid(g in [x['mode'] for x in j['groups']],'组不存在')
        root=JOBS/job/g
    else:
        meta(ACCOUNTS,key)
        root=bookdir(key)
    dbpath=root/'paper.sqlite'
    if not dbpath.exists():return {'empty':True}
    with contextlib.closing(sqlite3.connect(dbpath)) as db:
        f=db.execute('select data from frozen').fetchone()
        if not f:return {'empty':True}
        cfg=json.loads(f[0])
        history=[]
        points=[]
        rvals=[]
        last=None
        for n,body in db.execute('select seq,body from events order by seq'):
            row=json.loads(body)
            ev=row['event']
            last=row['state']
            if ev['kind'] not in ('shadow','start'):continue
            d=ev['data']
            stamp=d.get('asof',ev['at'])
            points.append([stamp,float(last['equity'])])
            if d.get('R') is not None:rvals.append(d['R'])
            dec=d.get('step',{}).get('decision') or {}
            if dec or row['results'] or d.get('done'):
                history.append(dict(seq=n,at=stamp,episode=d.get('episode'),market=d.get('market'),
                    R=d.get('R'),note=d.get('reason') or dec.get('reason'),action=dec.get('action'),
                    legs=row['results'],pending=d.get('pending'),qty=last['qty'],equity=last['equity']))
        if not last:return {'empty':True}
        a=last.get('stats',{})
        w,l=a.get('wins',0),a.get('losses',0)
        return dict(cfg=cfg,state=last,points=points,history=history[::-1],rvals=rvals,
                    win=w/a['n'] if a.get('n') else None,
                    ratio=float(a['gain'])*l/(float(a['loss'])*w) if w and l else None)

def dispatch(engine,action,b):
    key=b.get('id','')
    if action=='live':
        cmd=b['cmd']
        if cmd=='全部停止':halt(engine)
        elif cmd in ('开始','继续'):
            valid(llm.ready(),'请先在设置中保存本次密钥')
            llm.stopped=False
            if engine.paused:engine.toggle_pause()
        elif cmd in ('暂停','停止'):
            engine.paused=True
            llm.stopped=cmd=='停止'
        return progress(engine)
    if action=='home':
        return dict(usage=llm.model_config()['usage'],cards=len(rows(live_id())),active=alive(),phase=progress(engine))
    if action=='status':
        jobs=objects(JOBS)
        for j in jobs:
            j['active']=alive() and j['id']==running
            if not j['active'] and j['status'] in ('下载并校验主周期','下载并校验大周期','请求模型','准备数据','训练中','生成经验卡'):
                j['status']='中断待恢复'
        return dict(jobs=jobs,active=active,next=read(ROOT/'active.json','default'),libraries=objects(LIB),
             accounts=objects(ACCOUNTS),backups=[dict(id=f.stem,name=read(f)['info']['name'],time=f.stat().st_mtime)
             for f in sorted((ROOT/'backups').glob('*.json'),key=lambda x:x.stat().st_mtime,reverse=True)],
             model=llm.model_config(),live=progress(engine),cycles=C.CYCLES)
    if action=='progress':return progress(engine)
    if action=='account':return account(key)
    if action=='new_account':
        lib=meta(LIB,b['library'])
        valid(not lib['owner'],'实验库请先复制')
        new=uid()
        acc=Book(bookdir(new))
        acc.setup(*[str(b[k]) for k in ('initial','fee','slip')])
        acc.j.close()
        write(ACCOUNTS/new/'info.json',dict(id=new,name=title(b['name']),created=time.time(),library=lib['id']))
        return dict(id=new)
    if action=='activate':
        meta(ACCOUNTS,key)
        write(ROOT/'active.json',key)
        return {}
    if action=='use':
        lib=meta(LIB,key)
        valid(not lib['owner'],'请先复制实验库')
        valid(engine.paused and not engine.ai_busy and engine.runner is None and not engine._checkpoint_path.exists(),
              '前瞻库只可在暂停且无活动局时切换。也可创建新账户，切换后重启')
        info=meta(ACCOUNTS,active)
        info['library']=key
        write(ACCOUNTS/active/'info.json',info)
        bind(key)
        return {}
    if action=='new':return dict(id=library(b['name']))
    if action=='clone':return dict(id=clone(snapshot(key),b['name']))
    if action=='import':return dict(id=clone(b['data'],b['name'],external=True))
    if action=='backup':
        write(ROOT/'backups'/(uid()+'.json'),snapshot(key))
        return {}
    if action=='restore':
        path(ROOT/'backups',key)
        return dict(id=clone(read(ROOT/'backups'/(key+'.json')),b['name']))
    if action=='flags':
        m=meta(LIB,key)
        valid(not m['owner'],'实验快照不可改，请复制')
        if key==live_id():
            valid(engine.paused and not engine.ai_busy,'请先暂停前瞻 AI')
        m.update({k:bool(b[k]) for k in ('seed','retrieve','learn','frozen')})
        write(LIB/key/'info.json',m)
        audit(key,dict(action='flags',settings=m))
        if key==live_id(): bind(key)
        return {}
    if action=='export':
        return snapshot(key)
    if action=='browse':
        meta(LIB,key)
        items=rows(key,b.get('archive',False))
        q=b.get('q','').strip().lower()
        cycle=b.get('cycle','')
        filtered=[r for r in items if (not cycle or r['cycle']==cycle) and (not q or q in json.dumps(r,ensure_ascii=False).lower())]
        offset=max(0,int(b.get('page',0))*25)
        events=cards._load(LIB/key/'events.jsonl')
        return dict(count=len(items),matches=len(filtered),cards=filtered[::-1][offset:offset+25],
            counts=[dict(cycle=c,total=len(rs),wins=sum((cards.selection_score(x) or 0)>0 for x in rs),
                         losses=sum((cards.selection_score(x) or 0)<0 for x in rs))
                    for c in C.CYCLES for rs in [[r for r in items if r['cycle']==c]]],
            events=events[-60:][::-1],log=cards._load(library_dir(key)/'_compress_log.jsonl')[-30:][::-1])
    if action=='start':
        valid(not alive(),'请先暂停运行中的历史任务')
        j=prepare(b,b.get('compare') is True)
        start(j)
        return dict(id=j['id'])
    if action=='control':
        j=meta(JOBS,key)
        cmd=b['cmd']
        if cmd=='继续':start(j)
        elif cmd in ('暂停','中止'):
            if alive() and running==key:write(JOBS/key/'cmd.json',cmd)
            elif cmd=='中止' and j['status'] not in end_states:
                j['status']='已中止'
                write(JOBS/key/'info.json',j)
        return {}
    raise ValueError('无此操作')

def install(app,engine):
    mutex=threading.Lock()
    @app.post('/api/lab/{action}')
    def api(action:str,body:dict):
        try:
            with mutex:
                return dict(ok=True,data=dispatch(engine,action,body))
        except Exception as e:
            msg=str(e) if type(e) is ValueError and any('\u4e00'<=s<='\u9fff' for s in str(e)) else '检查输入、记录及运行状态 · '+type(e).__name__
            return JSONResponse(dict(ok=False,error=msg[:180]))
