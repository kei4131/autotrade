"""实战看盘服务。启动：python -m web.server  然后打开 http://127.0.0.1:8777/

只绑定 127.0.0.1。/replay/ 下是原来的回放器（viz 目录）。
"""
from __future__ import annotations
import sys
from uuid import uuid4
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from sim import config as C
from sim.config import CYCLES
from web.card_browser import browse_cards
from web.live import LiveEngine, saved_market

STATIC = Path(__file__).resolve().parent / "static"
PORT = 8777
RUN_ID = uuid4().hex

app = FastAPI(title="Self-Evolving Trader Live")
manager = None
import workspace2 as ws
from web import live,lab
ws.bind(ws.live_id())
settings=live.SETTINGS_FILE
if ws.active!='default':
    live.LIVE_EP_DIR=ws.ACCOUNTS/ws.active/'episodes'
    settings=ws.ACCOUNTS/ws.active/'market.json'
symbol, interval, source = saved_market(settings)
engine = LiveEngine(symbol, interval, source=source,settings_path=settings)
engine.paused = True
from accounting import Book
from sim import llm,cards
book = Book(ws.bookdir(ws.active))
engine.book=book
llm.record=lambda x:lab.record(book,x)
cards.audit=lambda data:(book.event('evolution',data),ws.trace_live(data))
lab.install(app,engine)

@app.middleware('http')
async def local(req: Request, call_next):
    if req.headers.get('host') not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}'):
        return JSONResponse({'error':'local only'},403)
    if req.method!='GET' and req.headers.get('origin')!='http://'+req.headers['host']:
        return JSONResponse({'error':'same origin required'},403)
    resp=await call_next(req)
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'"
    return resp


@app.on_event("startup")
def _start():
    import threading
    threading.Thread(target=(manager or engine).start, daemon=True).start()


@app.on_event('shutdown')
def _stop():
    lab.stop_jobs()
    (manager or engine).stop()



def _read(method, *args):
    if manager is not None:
        data = manager.read(method, *args)
    else:
        data = getattr(engine, method)(*args)
        if method in ('state', 'get_config'):
            data = dict(data, multi_market=False)
    if method == 'state':
        data['run_id'] = RUN_ID
    return JSONResponse(data)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/state")
def api_state():
    return _read('state')


@app.get("/api/bars")
def api_bars():
    return _read('bars')


@app.get("/api/heat")
def api_heat(since: int = 0):
    return _read('heat_payload', since)


@app.get("/api/trace")
def api_trace():
    return _read('trace')


@app.post("/api/toggle")
def api_toggle(req: Request):
    if manager is not None:
        return JSONResponse(manager.toggle(req.headers.get('x-market-id')))
    return JSONResponse({"paused": engine.toggle_pause(), "needs_model":not llm.ready()})


@app.post("/api/switch")
async def api_switch(req: Request):
    body = await req.json()
    if manager is not None:
        return await run_in_threadpool(manager.set_config, body, req.headers.get('x-market-id'), switch_only=True)
    return JSONResponse(engine.request_switch(body.get("symbol"), body.get("interval"), body.get("source")))


@app.get("/api/config")
def api_config():
    return _read('get_config')


@app.post("/api/config")
async def api_set_config(req: Request):
    body = await req.json()
    if manager is not None:
        return await run_in_threadpool(manager.set_config, body, req.headers.get('x-market-id'))
    if "model" in body and (not engine.paused or engine.ai_busy):
        return JSONResponse({"ok":False,"error":"请先暂停 AI，等待当前请求结束再修改模型"})
    result = await run_in_threadpool(engine.set_config,body)
    if result.get('config') is not None:
        result['config']['multi_market'] = False
    return JSONResponse(result)


@app.get("/api/experience-cards")
def api_experience_cards(source: str = "backtest", cycle: str = CYCLES[0], page: int = Query(1, ge=1)):
    if source not in ("backtest", "live") or cycle not in CYCLES:
        return JSONResponse({"error": "无效的经验卡来源或市场周期"}, status_code=400)
    return JSONResponse(browse_cards(source, cycle, page), headers={"Cache-Control": "no-store"})


@app.get('/api/research')
def research():
    return dict(account=book.summary(),model=llm.model_config())

@app.post('/api/research')
async def setup(req:Request):
    try:
        b=await req.json()
        book.setup(str(b['initial']),str(b['fee']),str(b['slip']))
        return {'ok':True}
    except Exception:
        return {'ok':False,'error':'检查初始资金与费率。已启动的账本不能重置'}

@app.post('/api/model/test')
def test_connection():
    try:
        llm.chat('Reply OK.','OK',max_tokens=32,purpose='test')
        return {'ok':True}
    except RuntimeError as e:
        return {'ok':False,'error':str(e)}
    except Exception:
        return {'ok':False,'error':'连接测试失败'}

@app.get("/api/stream")
def api_stream():
    """AI 实时分析：SSE 流式推送（思考 + 正文增量）。"""
    return StreamingResponse((manager or engine).stream_events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
