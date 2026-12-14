"""Only user-generated C1/C2 records. Switch profiles after a complete import."""
import json, os, hashlib, shutil, sqlite3, uuid, zipfile, contextlib
from pathlib import Path

def current(home):
    p=home/'current'
    key=p.read_text('ascii') if p.exists() else 'primary'
    if key!='primary' and uuid.UUID(key).hex!=key: raise ValueError('数据标识无效')
    d=home/'profiles'/key
    if p.exists() and not d.is_dir():raise ValueError('活动数据缺失')
    d.mkdir(parents=True,exist_ok=True)
    return d

def allowed(k):
    if not k or any(c in k for c in '\\:\0') or any(x in ('','.','..') or x.endswith((' ','.')) or x.upper().split('.')[0] in ('CON','PRN','NUL','AUX') for x in k.split('/')):return False
    if k in ('research_model.json','web/.live_settings.json','web/.heat_cache.jsonl','web/.heat_spot_cache.jsonl','welcome.json'):return True
    return k.startswith(('lab/','research/','data/','episodes_live/','knowledge/cards/','knowledge/cards_live/')) and k.endswith(('.json','.jsonl','.json.gz','.sqlite','.sqlite3','.sqlite-wal','.sqlite3-wal','.csv'))

def records(src):
    for d in ['lab','research','data','episodes_live','knowledge/cards','knowledge/cards_live','web','research_model.json','welcome.json']:
        p=src/d
        for f in (p.rglob('*') if p.is_dir() else [p]):
            k=f.relative_to(src).as_posix()
            if allowed(k) and f.is_file() and f.resolve().is_relative_to(src.resolve()):yield k,f

def digest(f):
    with f.open('rb') as a:return hashlib.file_digest(a,'sha256').hexdigest()

def backup(src,dest):
    tmp=dest.with_suffix('.zip.part')
    hashes={}
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
        for k,f in records(src):
            hashes[k]=digest(f)
            z.write(f,k)
        z.writestr('manifest',json.dumps(hashes))
    with zipfile.ZipFile(tmp) as z:
        if z.testzip():raise ValueError('备份校验失败')
    tmp.replace(dest)

def restore(home,src):
    key=uuid.uuid4().hex
    tmp=home/'profiles'/key
    tmp.mkdir(parents=True)
    try:
        if src.is_dir():
            for k,f in records(src):
                out=tmp/k
                out.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(f,out)
        else:
            with zipfile.ZipFile(src) as z:
                hashes=json.loads(z.read('manifest'))
                if set(z.namelist())!=set(hashes)|{'manifest'}:raise ValueError('清单不符')
                if sum(x.file_size for x in z.infolist())>shutil.disk_usage(tmp).free-100000000:raise ValueError('剩余空间不足')
                for k,h in hashes.items():
                    if not allowed(k):raise ValueError('不支持的数据文件')
                    f=tmp/k
                    f.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(k) as a,f.open('xb') as b:shutil.copyfileobj(a,b)
                    if digest(f)!=h:raise ValueError('校验失败')
        if not any(tmp.iterdir()):raise ValueError('未找到可迁移数据')
        for k,f in records(tmp):
            if k.endswith('.json'):
                obj=json.loads(f.read_text('utf8'))
                if k=='research_model.json' and not set(obj)<=set('base model timeout limit input_price output_price'.split()):raise ValueError('模型设置格式不符')
            if k.endswith(('.sqlite','.sqlite3')):
                with contextlib.closing(sqlite3.connect(f)) as db:
                    if db.execute('pragma quick_check').fetchone()!=('ok',):raise ValueError('数据库异常')
        p=home/'next'
        p.write_text(key,'ascii')
        p.replace(home/'current')
    except Exception:
        shutil.rmtree(tmp,ignore_errors=True)
        raise
