# PyInstaller onedir. Qt hooks bundle WebEngineProcess, resources and locales.
from PyInstaller.utils.hooks import collect_data_files
data=[('web/static','web/static'),('knowledge/seed','knowledge/seed'),('LICENSE','.'),('APACHE-2.0.txt','.')]+collect_data_files('certifi')
a=Analysis(['AutoTrade.py'],datas=data,hiddenimports=['uvicorn.logging','uvicorn.loops.asyncio','uvicorn.protocols.http.h11_impl','uvicorn.lifespan.on','websocket','worker','history','PySide6.QtSvg'],excludes=['pytest','tkinter','IPython','matplotlib','scipy','notebook'])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='AutoTrade',console=False,upx=False)
coll=COLLECT(exe,a.binaries,a.datas,upx=False,name='AutoTrade')
