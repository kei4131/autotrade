"""C1 Windows desktop entry. No automatic installation on startup."""
import sys
import os
import socket
import time
import threading
from pathlib import Path
from hashlib import sha256
from uuid import uuid4

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
os.chdir(ROOT)
URL='http://127.0.0.1:8777/'
RUN=ROOT/'.research-running'
STOP=ROOT/'.research-stop'

def verify():
    count=0
    for line in (ROOT/'SHA256SUMS').read_text(encoding='utf8').splitlines():
        h,name=line.split('  ',1)
        f=ROOT/name
        if not f.is_file() or sha256(f.read_bytes()).hexdigest()!=h:
            raise SystemExit('文件缺失或被修改，请重新解压到新目录 '+name)
        count+=1
    print('校验成功',count,'个文件')

def stop():
    if not RUN.is_file():
        print('此目录没有运行实例')
        return
    sid=RUN.read_text().strip()
    STOP.write_text(sid)
    print('已请求正常退出，等待模型请求和本地存档完成…')
    for _ in range(300):
        if not RUN.exists():
            print('已停止')
            return
        time.sleep(.1)
    raise SystemExit('尚未确认停止，请查看启动窗口。如已异常退出，下次启动将检查存档。')

def check():
    verify()
    import importlib.metadata as md
    for row in (ROOT/'requirements.txt').read_text().splitlines():
        name,version=row.split()[0].split('==')
        if md.version(name)!=version:
            raise SystemExit('版本不匹配 '+name)
    import pandas,numpy,websocket,fastapi,httpx,uvicorn
    print('依赖版本与导入正常',sys.version.split()[0])
    print('本地地址',URL,'运行标记',RUN.exists())

def launch():
    import uvicorn
    sock=socket.socket()
    if os.name!="nt":
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    try:
        sock.bind(('127.0.0.1',8777))
    except OSError:
        raise SystemExit('端口 8777 已占用，请确认研究版是否已启动。')
    from web.server import app,engine,book
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8777,
        access_log=False,log_level='warning',timeout_graceful_shutdown=8))
    sid=uuid4().hex
    STOP.unlink(missing_ok=True)
    RUN.write_text(sid)
    def monitor():
        while not server.started and not server.should_exit:
            time.sleep(.2)
        print('虚拟研究版已启动',URL,'请保持窗口开启。')
        try:
            if os.name=='nt':
                os.startfile(URL)
        except OSError:
            print('请手动打开上述网址')
        while not server.should_exit:
            if STOP.exists() and STOP.read_text().strip()==sid:
                engine.paused=True
                while engine.ai_busy:
                    time.sleep(.3)
                engine._stop_event.set()
                server.should_exit=True
                return
            time.sleep(.3)
    threading.Thread(target=monitor,daemon=True).start()
    try:
        server.run(sockets=[sock])
    finally:
        if book.j:
            book.event('heartbeat',dict(action='shutdown'))
            book.j.close()
        RUN.unlink(missing_ok=True)
        STOP.unlink(missing_ok=True)

if __name__=='__main__':
    {'start':launch,'stop':stop,'check':check,'verify':verify}[sys.argv[1]]()
