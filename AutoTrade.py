"""AutoTrade • desktop host. No shell, browser or installed Python needed in the frozen app."""
import multiprocessing as mp
if __name__=='__main__':
    mp.freeze_support()
import os,sys,time,threading,socket,tempfile,logging,json
from pathlib import Path
import vault

def main():
    from PySide6.QtWidgets import (QApplication,QMainWindow,QSystemTrayIcon,QMenu,QMessageBox,QDialog,
        QFileDialog,QFormLayout,QLineEdit,QComboBox,QLabel,QDialogButtonBox,QPlainTextEdit,QVBoxLayout)
    from PySide6.QtGui import QIcon,QDesktopServices
    from PySide6.QtCore import QUrl,QTimer,QLockFile,QSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile
    smoke='--smoke' in sys.argv
    home=Path(tempfile.mkdtemp()) if smoke else Path(os.getenv('LOCALAPPDATA',Path.home()/'.local/share'))/'AutoTrade'
    home.mkdir(exist_ok=True,parents=True)
    compat=home/'software-rendering'
    software='--software' in sys.argv or compat.is_file()
    if software:
        from PySide6.QtCore import Qt
        QApplication.setAttribute(Qt.AA_UseSoftwareOpenGL)
        os.environ['QTWEBENGINE_CHROMIUM_FLAGS']=os.getenv('QTWEBENGINE_CHROMIUM_FLAGS','')+' --disable-gpu --disable-gpu-compositing'
    soak=smoke and '--soak' in sys.argv
    app=QApplication(['AutoTrade'])
    app.setApplicationName('AutoTrade')
    app.setStyle('Fusion')
    app.setStyleSheet('QDialog,QMenu,QMenuBar,QMessageBox,QPlainTextEdit{background:#101c29;color:#edf5ff} QLabel,QPushButton,QComboBox,QLineEdit{color:#eaf1f8;font-size:14px;padding:6px} QLineEdit,QComboBox,QPushButton{background:#1c3042;border:1px solid #375168;border-radius:4px} QPushButton:hover,QMenu::item:selected{background:#137765} QMenu::item{padding:7px 18px}')
    lock=QLockFile(str(home/'instance.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None,'AutoTrade','程序已运行，请查看任务栏或系统托盘。')
        return 1
    from logging.handlers import RotatingFileHandler
    log=home/'运行.log'
    logger=logging.getLogger('desktop')
    logger.propagate=False
    logger.setLevel(logging.INFO)
    handler=RotatingFileHandler(log,maxBytes=1024*1024,backupCount=3,encoding='utf8')
    handler.setFormatter(logging.Formatter('%(asctime)s  %(message)s'))
    logger.addHandler(handler)
    root=vault.current(home)
    os.environ['AUTOTRADE_PROFILE']=str(root)
    previous=(home/'running').exists()
    (home/'running').touch()
    logger.info('启动 · '+('上次退出未完成' if previous else '模拟模式'))
    import uvicorn
    from web import server as api
    from sim import llm
    engine=api.engine
    worker_ok=False
    if smoke:
        engine.start=lambda:None
        # No remote calls or credentials. Require a frozen child to see the pause marker.
        from worker import study
        k=api.ws.uid()
        probe_dir=api.ws.JOBS/k
        api.ws.write(probe_dir/'info.json',dict(id=k,rules={},status='待启动'))
        api.ws.write(probe_dir/'cmd.json','暂停')
        child=mp.get_context('spawn').Process(target=study,args=(k,''),daemon=True)
        child.start()
        child.join(40)
        if child.is_alive():
            child.terminate()
            child.join()
        worker_ok=child.exitcode==0 and api.ws.read(probe_dir/'info.json')['status']=='已暂停'
        import shutil
        shutil.rmtree(probe_dir)
        if not worker_ok:raise RuntimeError('模拟训练进程未正常返回')
        if QLockFile(str(home/'instance.lock')).tryLock(0):raise RuntimeError('单实例检测失败')
    if soak:
        import render_check
        tick=render_check.feed(engine)
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    api.PORT=sock.getsockname()[1]
    url=f'http://127.0.0.1:{api.PORT}/'
    server=uvicorn.Server(uvicorn.Config(api.app,host='127.0.0.1',port=api.PORT,access_log=False,
         log_config=None,log_level='error',loop='asyncio',http='h11',ws='none',timeout_graceful_shutdown=5))
    thread=threading.Thread(target=server.run,kwargs=dict(sockets=[sock]),daemon=True)
    thread.start()
    icon=QIcon(str(api.STATIC/'logo.svg'))
    app.setWindowIcon(icon)
    def wizard():
        box=QDialog(win)
        box.setWindowTitle('欢迎使用 AutoTrade')
        form=QFormLayout(box)
        form.addRow(QLabel('纯模拟 · 仅连接你确认的兼容服务。也可跳过，先查看市场。'))
        provider=QComboBox()
        provider.addItems(['自定义兼容服务','OpenAI','DeepSeek'])
        base,model,key,money,symbol=[QLineEdit(x) for x in ('','','','10000','BTCUSDT')]
        key.setEchoMode(QLineEdit.Password)
        def preset(i):
            base.clear()
            key.clear()
            model.setText(['','gpt-4o-mini','deepseek-chat'][i])
            base.setPlaceholderText('请核对供应商官方 HTTPS 地址，通常以 /v1 结束')
        provider.currentIndexChanged.connect(preset)
        for title,w in zip(['供应商模板','API Base URL','模型 ID','本次 API Key','初始资金 · USDT','默认现货品种'],[provider,base,model,key,money,symbol]):
            form.addRow(title,w)
        money.setEnabled(not api.book.j)
        form.addRow(QLabel('默认单边手续费 10 bp、滑点 2 bp。自定义费率请跳过后进入设置。'))
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('保存并进入')
        buttons.button(QDialogButtonBox.Cancel).setText('跳过')
        def save():
            try:
                if not 1<=float(money.text())<=1e12:raise ValueError()
                if any(w.text() for w in (base,model,key)):
                    llm.set_overrides(base=base.text(),model=model.text(),key=key.text())
                result=engine.request_switch(symbol.text(),'15m','binance_spot')
                if not result['ok']:raise ValueError()
                if not api.book.j:api.book.setup(money.text(),'10','2')
                box.accept()
            except Exception: QMessageBox.warning(box,'未完成','请核对 HTTPS 基址、模型、密钥、资金和品种。')
        buttons.accepted.connect(save)
        buttons.rejected.connect(box.reject)
        form.addRow(buttons)
        box.exec()
        key.clear()
        api.ws.write(root/'welcome.json',True)
    class Window(QMainWindow):
        exiting=False
        def closeEvent(self,e):
            if self.exiting:
                e.accept()
                return
            e.ignore()
            if smoke:return
            q=QMessageBox(self)
            q.setWindowTitle('退出 AutoTrade')
            q.setText('后台运行仍可能产生模型费用。退出会保留任务进度。')
            hide=q.addButton('转到托盘',QMessageBox.ActionRole) if tray.isVisible() else None
            end=q.addButton('完全退出',QMessageBox.DestructiveRole)
            q.addButton('取消',QMessageBox.RejectRole)
            q.exec()
            if hide and q.clickedButton()==hide:self.hide()
            if q.clickedButton()==end:finish()
    win=Window()
    win.resize(1440,920)
    win.setMinimumSize(960,640)
    win.setWindowTitle('AutoTrade   /   模拟研究')
    view=QWebEngineView(win)
    class Page(QWebEnginePage):
        def acceptNavigationRequest(self,u,t,main):
            return u.toString().startswith(url) or u.toString()=='about:blank'
        def createWindow(self,*a):return None
    profile=QWebEngineProfile(win)
    page=Page(profile,view)
    view.setPage(page)
    events=dict(loads=0,crashes=0,software=software)
    def loaded():
        events['loads']+=1
        logger.info('页面加载 %s',events)
    def crashed(status,code):
        events['crashes']+=1
        logger.error('渲染进程异常 %s %s',status,code)
    view.loadStarted.connect(loaded)
    page.renderProcessTerminated.connect(crashed)
    gpujs="""(()=>{const g=document.createElement('canvas').getContext('webgl');if(!g)return 'WebGL unavailable';const ext=g.getExtension('WEBGL_debug_renderer_info');return String(g.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:g.RENDERER)).slice(0,160)})()"""
    def renderer(v):
        events['renderer']=v
        logger.info('渲染检测 %s',v)
    view.loadFinished.connect(lambda ok:page.runJavaScript(gpujs,renderer) if ok else logger.warning('页面未加载'))
    diag=QTimer(win)
    diag.timeout.connect(lambda:page.runJavaScript('JSON.stringify(window.renderStats)',lambda s:logger.info('绘制统计 %s',s)))
    diag.start(30000)
    win.setCentralWidget(view)
    def download(item):
        if item.downloadFileName().lower().endswith('.json'):
            name,_=QFileDialog.getSaveFileName(win,'导出经验库','经验库.json','JSON (*.json)')
            if name:
                item.setDownloadDirectory(str(Path(name).parent))
                item.setDownloadFileName(Path(name).name)
                item.accept()
    profile.downloadRequested.connect(download)
    tray=QSystemTrayIcon(icon,win)
    menu=QMenu(win)
    def show():
        win.showNormal()
        win.raise_()
        win.activateWindow()
    def halt():
        api.lab.halt(engine)
        logger.info('停止前瞻并暂停历史任务')
    def finish():
        if win.exiting:return
        win.exiting=True
        halt()
        tray.hide()
        win.hide()
        app.quit()
    menu.addAction('显示 AutoTrade',show)
    menu.addAction('停止全部任务',halt)
    menu.addAction('退出',finish)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason:show() if reason==QSystemTrayIcon.Trigger else None)
    if QSystemTrayIcon.isSystemTrayAvailable():tray.show()
    operation=[]
    def transfer(mode):
        if operation:return
        if mode=='导出':
            (home/'backups').mkdir(exist_ok=True)
            f=QFileDialog.getSaveFileName(win,'备份全部数据',str(home/'backups'/time.strftime('AutoTrade-%Y%m%d-%H%M%S.zip')),'备份 (*.zip)')[0]
        elif mode=='迁移':f=QFileDialog.getExistingDirectory(win,'选择已经停机的 C1 / C2 程序根目录')
        else:f=QFileDialog.getOpenFileName(win,'恢复本人可信的备份','','备份 (*.zip)')[0]
        if not f:return
        if Path(f).resolve().is_relative_to(root.resolve()):
            QMessageBox.warning(win,'选择位置','请选择当前运行目录以外的位置。')
            return
        if QMessageBox.question(win,mode,'将停止任务并退出后处理。只使用自己可信的数据，旧数据保留。继续？')==QMessageBox.Yes:
            operation.extend([mode,Path(f)])
            finish()
    def logs():
        d=QDialog(win)
        d.setWindowTitle('运行日志 · 近期事件')
        a=QPlainTextEdit(log.read_text('utf8')[-12000:])
        a.setReadOnly(True)
        QVBoxLayout(d).addWidget(a)
        d.resize(760,480)
        d.exec()
    data=win.menuBar().addMenu('数据')
    data.addAction('备份 / 导出全部',lambda:transfer('导出'))
    data.addAction('从备份恢复',lambda:transfer('恢复'))
    data.addAction('迁移 C1 / C2 数据',lambda:transfer('迁移'))
    data.addAction('打开用户数据目录',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(home))))
    win.menuBar().addAction('运行日志',logs)
    mode=win.menuBar().addAction('软件渲染兼容模式')
    mode.setCheckable(True)
    mode.setChecked(software)
    def change_mode(on):
        if on:compat.touch()
        else:compat.unlink(missing_ok=True)
        QMessageBox.information(win,'渲染方式','设置已保存，请完全退出并重新启动后生效。')
    mode.triggered.connect(change_mode)
    win.menuBar().addAction('停止全部任务',halt)
    win.menuBar().addAction('完全退出',finish)
    if os.name=='nt' and getattr(sys,'frozen',False) and not smoke:
        autostart=win.menuBar().addAction('登录后启动')
        reg=QSettings(r'HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run',QSettings.NativeFormat)
        autostart.setCheckable(True)
        autostart.setChecked(reg.contains('AutoTrade'))
        autostart.triggered.connect(lambda on:reg.setValue('AutoTrade','"'+sys.executable+'"') if on else reg.remove('AutoTrade'))
    deadline=time.monotonic()+60
    def wait():
        if server.started:
            if not smoke and not (root/'welcome.json').exists() and not api.book.j:wizard()
            view.load(QUrl(url))
            if previous:QMessageBox.warning(win,'恢复检查','上次未正常退出，请检查账本、行情覆盖和训练进度。AI 保持暂停。')
        elif time.monotonic()>deadline or not thread.is_alive():
            if not smoke: QMessageBox.critical(win,'启动失败','本地服务未能就绪，请检查用户数据目录及磁盘。')
            finish()
        else:QTimer.singleShot(100,wait)
    last=['']
    def monitor():
        try:
            s=api.lab.progress(engine)
            msg=s['phase']+(' · 历史任务运行中' if api.lab.alive() else '')
            if msg!=last[0]:
                last[0]=msg
                logger.info(msg)
                tray.setToolTip('AutoTrade · '+msg)
                win.setWindowTitle('AutoTrade   /   纯模拟    ·    '+msg)
            if not thread.is_alive() and not win.exiting:
                if not smoke:QMessageBox.warning(win,'异常','内部服务停止，退出后请重启检查。')
                finish()
        except Exception:logger.warning('状态暂不可读')
    timer=QTimer(win)
    timer.timeout.connect(monitor)
    timer.start(1800)
    result={}
    if soak:
        render_check.run(win,page,tick,result,finish,events,int(sys.argv[sys.argv.index('--soak')+1]))
    elif smoke:
        def check(v):
            if v:
                result['ui']=True
                QTimer.singleShot(1400,capture)
            elif not win.exiting:QTimer.singleShot(400,probe)
        def capture():
            win.grab().save(str(Path.cwd()/'desktop-smoke.png'))
            finish()
        def probe():
            page.runJavaScript("document.querySelectorAll('#labnav button').length===7 && !!document.querySelector('#acc') && !!window.LightweightCharts && !!document.querySelector('#homeMeter b')",check)
        view.loadFinished.connect(lambda ok:probe() if ok else None)
        QTimer.singleShot(70000,finish)
    win.show()
    QTimer.singleShot(0,wait)
    app.exec()
    timer.stop()
    halt()
    while engine.ai_busy: time.sleep(.1)
    engine._stop_event.set()
    server.should_exit=True
    thread.join(45)
    if thread.is_alive():raise RuntimeError('后台未正常退出')
    if api.book.j:
        api.book.event('heartbeat',dict(action='shutdown'))
        api.book.j.close()
    sock.close()
    (home/'running').unlink(missing_ok=True)
    logger.info('服务已关闭')
    if operation:
        mode,f=operation
        try:
            if mode=='导出':vault.backup(root,f)
            else:vault.restore(home,f)
            QMessageBox.information(None,mode,'处理完成，请重新打开 AutoTrade。')
        except Exception:
            QMessageBox.critical(None,mode,'处理失败。请检查数据完整性、空间和权限，原目录保留。')
    if smoke:
        with socket.socket() as test:
            test.settimeout(2)
            closed=test.connect_ex(('127.0.0.1',api.PORT))!=0
        result.update(worker=worker_ok,lock=True,shutdown=not thread.is_alive() and closed,backend=server.started,tray_available=tray.isSystemTrayAvailable())
        Path('desktop-smoke.json').write_text(json.dumps(result))
        return 0 if result.get('ui') and result['backend'] and result['shutdown'] else 2
    return 0
if __name__=='__main__':
    for stream in ('stdout','stderr'):
        if getattr(sys,stream) is None:setattr(sys,stream,open(os.devnull,'w'))
    try:sys.exit(main())
    except Exception as exc:
        if '--smoke' in sys.argv:
            import traceback
            Path('smoke-error.txt').write_text(traceback.format_exc(),encoding='utf8')
        elif os.name=='nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,'启动或退出异常，请保留用户数据。错误类型 '+type(exc).__name__,'AutoTrade',16)
        raise
