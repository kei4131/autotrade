"""C2 on-disk research objects. Directories are identified by generated IDs."""
import json, os, re, time, uuid, hashlib, threading
from pathlib import Path
from sim import config as C, cards, prompt
from ledger import pack

ROOT=C.ROOT/'lab'
LIB=ROOT/'libraries'
JOBS=ROOT/'jobs'
ACCOUNTS=ROOT/'accounts'
CACHE=ROOT/'prices'
for d in (LIB,JOBS,ACCOUNTS,CACHE,ROOT/'backups'):
    d.mkdir(exist_ok=True,parents=True)
lock=threading.RLock()
def valid(test,why):
    if not test: raise ValueError(why)
def uid():
    return uuid.uuid4().hex[:16]
def path(folder,key):
    valid(isinstance(key,str) and re.fullmatch('[0-9a-f]{16}|default',key),'无效编号')
    return folder/key
def read(p,default=None):
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else default
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.'+uid()+'.tmp')
    with tmp.open('w',encoding='utf8') as f:
        json.dump(obj,f,ensure_ascii=False,allow_nan=False,default=lambda x:x.item())
        f.flush()
        os.fsync(f.fileno())
    for i in range(8):
        try:
            os.replace(tmp,p)
            return
        except PermissionError:
            time.sleep(.04)
    os.replace(tmp,p)
def objects(folder):
    return sorted([read(p) for p in folder.glob('*/info.json')],key=lambda x:x['created'],reverse=True)
def meta(folder,key):
    obj=read(path(folder,key)/'info.json')
    valid(obj,'记录不存在')
    return obj
def title(name):
    valid(isinstance(name,str) and 0<len(name.strip())<=60,'请输入 1–60 字名称')
    return name.strip()
def library_dir(key):
    return C.ROOT/'knowledge/cards' if key=='default' else path(LIB,key)/'cards'
def library(name,key=None,**kw):
    key=key or uid()
    m=dict(id=key,name=title(name),created=time.time(),frozen=False,retrieve=True,learn=True,seed=True,
           cutoff=0,owner='',origin='空库')
    m.update(kw)
    write(path(LIB,key)/'info.json',m)
    return key
if not (LIB/'default/info.json').exists():
    library('前瞻主库','default')
if not (ACCOUNTS/'default/info.json').exists():
    write(ACCOUNTS/'default/info.json',dict(id='default',name='前瞻主账户',created=time.time(),library='default'))
active=read(ROOT/'active.json','default')
def bookdir(key):
    return C.ROOT/'research' if key=='default' else path(ACCOUNTS,key)/'book'
def live_id():
    return meta(ACCOUNTS,active)['library']
def bind(key):
    m=meta(LIB,key)
    C.CARDS_DIR=library_dir(key)
    C.COMPRESSED_OUT_DIR=C.CARDS_DIR/'compressed_out'
    C.COMPRESS_LOG=C.CARDS_DIR/'_compress_log.jsonl'
    cards.retrieve_enabled=m['retrieve']
    cards.learn_enabled=m['learn'] and not m['frozen']
    prompt.seed_enabled=m['seed']
    return m
def rows(key,archive=False):
    d=library_dir(key)
    if archive: d=d/'compressed_out'
    return [r for cycle in C.CYCLES for r in cards.load_cards(cycle,directory=d)]
def audit(key,d):
    p=path(LIB,key)/'events.jsonl'
    with lock:
        with p.open('a',encoding='utf8') as f:
            f.write(json.dumps(dict(at=time.time(),**d),ensure_ascii=False,default=lambda x:x.item())+'\n')
def snapshot(key):
    with cards._cards_lock,lock:
        info=meta(LIB,key)
        return dict(format='C2.1',info=info,cards=rows(key),archive=rows(key,True),
                    events=cards._load(path(LIB,key)/'events.jsonl'),
                    log=cards._load(library_dir(key)/'_compress_log.jsonl'))
def horizon(obj):
    return max([obj['info'].get('cutoff',0)]+[max(c['meta']['end_time'],c['meta'].get('visible',0))
              for c in obj['cards']+obj['archive']])
def clone(obj,name,external=False,**kw):
    valid(obj.get('format')=='C2.1','只支持 C2 经验库备份')
    key=uid()
    dest=library_dir(key)
    seen=set()
    for part,d in [('cards',dest),('archive',dest/'compressed_out')]:
        table={c:[] for c in C.CYCLES}
        for card in obj[part]:
            m=card['meta']
            valid(card['cycle'] in table and card['card_id'] not in seen and
                  0<m['real_time_start']<=m['decision_time']<=m['end_time'] and
                  isinstance(card['reason'],str) and isinstance(card['decision'],dict) and
                  isinstance(card['result'],dict),'卡片缺字段、编号重复或时间无效')
            seen.add(card['card_id'])
            if external:
                m['visible']=max(int(time.time()),m.get('visible',0))
            table[card['cycle']].append(card)
        for cycle,rs in table.items():
            if rs: cards._write(d/(cycle+'.jsonl'),rs)
    for file,field in ((dest/'_compress_log.jsonl','log'),(LIB/key/'events.jsonl','events')):
        if obj.get(field):
            file.parent.mkdir(exist_ok=True,parents=True)
            cards._append(file,obj[field])
    options={k:bool(obj['info'][k]) for k in ('seed','retrieve','learn','frozen')}
    options.update(kw)
    return library(name,key,origin=('外部导入' if external else '复制')+' · '+str(obj['info']['id']),
                   cutoff=horizon(obj),**options)
def trace_live(data):
    key=live_id()
    if data['action']=='add':
        data=dict(action='add',ids=[c['card_id'] for c in data['cards']])
    audit(key,dict(source='前瞻',account=active,**data))
