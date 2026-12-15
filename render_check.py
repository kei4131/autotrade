"""R01 audit only, launched with --smoke --soak in a temporary profile."""
import time,json,math
from pathlib import Path

def feed(e):
    from web.binance_feed import add_indicators
    import pandas as pd
    e.source='binance_spot'
    e.symbol='BTCUSDT'
    e.interval='15m'
    e._activate_context()
    e.orderflow_on=e.heat_ai_on=False
    epoch=int(time.time())//3600*3600
    def series(n,step,tf):
        return add_indicators(pd.DataFrame([dict(time=epoch-i*step,open=100.,high=102.,low=98.,
          close=100+math.sin(i),tick_volume=100+i) for i in range(n,0,-1)]),tf)
    e.m15=series(250,900,'15m')
    e.h1=series(100,3600,'1h')
    start=time.monotonic()
    def tick():
        with e.lock:
            elapsed=time.monotonic()-start
            stamp=epoch+int(elapsed/45)*900
            if e.forming and e.forming['time']<stamp:
                e.m15.loc[len(e.m15)]=dict(e.forming,ema20=100.,atr=4.)
            e.price=100+math.sin(elapsed)
            e.forming=dict(time=stamp,open=100.,high=102.,low=98.,close=e.price,tick_volume=int(elapsed+1))
    def heat(since=0):
        return dict(key='test',step=900,col_sec=900,price=100,bin=1,cols=[dict(t=e.forming['time'],c=[[99,e.price],[101,-10]])],
                    vp=dict(bin=1,rows=[[99,20],[100,e.price]],poc=100,vah=101,val=99))
    tick()
    e.heat_payload=heat
    return tick

def run(win,page,tick,result,finish,events,duration):
    from PySide6.QtCore import QTimer
    clock=QTimer(win)
    clock.setInterval(1000)
    state=dict(start=None,visits=0,samples=0)
    def select(i):
        page.runJavaScript(f'document.querySelectorAll("#labnav button")[{i}]?.click()')
    def sample(s):
        if not s:return
        row=json.loads(s)
        if not state['start']:
            if not row['live']:
                select(1)
                return
            state['start']=time.monotonic()
        now=time.monotonic()-state['start']
        row.update(seconds=round(now,2),maximized=win.isMaximized(),minimized=win.isMinimized(),**events)
        with Path('frames.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        if row["live"] and not state.get("done"):state['samples']+=1
        if now>=duration and not state.get('done'):
            state['done']=True
            win.grab().save('live.png')
            # The uninterrupted interval precedes navigation and native window checks.
            def exercise(i=0):
                if i<10:
                    select(0 if i%2==0 else 1)
                elif i==10:win.showMaximized()
                elif i==11:win.showMinimized()
                elif i==12:win.showNormal()
                elif i==14:
                    page.runJavaScript(js,complete)
                    return
                QTimer.singleShot(2200 if i>=10 else 1150,lambda:exercise(i+1))
            def complete(raw):
                end=json.loads(raw)
                result['soak']=dict(end,seconds=now,samples=state['samples'],**events)
                result['ui']=bool(end['live'] and end['charts']==2 and events['loads']==1 and
                  end['streams']==1 and not end['errors'] and not events['crashes'] and
                  end['ticks']>=duration/4 and end['heat']>=duration/6 and state['samples']>=duration*.8)
                clock.stop()
                finish()
            exercise()
    js="""window.renderStats && JSON.stringify({...renderStats,live:!!document.querySelector('#labnav .on[data-id="1"]') && !!document.querySelector('#m15Chart canvas') && document.querySelector('#lab').hidden,selected:document.querySelector('#labnav .on')?.dataset.id,canvases:document.querySelectorAll('#m15Chart canvas,#h1Chart canvas').length})"""
    def step():
        tick()
        page.runJavaScript(js,sample)
    clock.timeout.connect(step)
    clock.start()
    QTimer.singleShot((duration+110)*1000,finish)
