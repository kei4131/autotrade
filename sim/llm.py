"""C1. One explicit OpenAI-compatible endpoint. Session credentials only."""
import json
import math
import threading
import time
from urllib.parse import urlsplit
import httpx
from .config import ROOT

_file=ROOT/'research_model.json'
_lock=threading.RLock()
stopped=False
_key=''
_settings=dict(base='',model='',timeout=90,limit=0,input_price=0.,output_price=0.)
if _file.exists():
    stored=json.loads(_file.read_text(encoding='utf8'))
    _settings.update({k:stored[k] for k in _settings if k in stored})
_usage=dict(calls=0,input=0,output=0,cost=0.,unknown=0)
record=lambda data: None

def model_config():
    return dict(_settings,has_key=bool(_key),key_mask='已设置',is_custom=bool(_settings['base']),usage=_usage.copy())

def ready():
    return bool(_key and _settings['base'] and _settings['model'])

def set_overrides(**m):
    global _key,_settings
    with _lock:
        base=str(m.get('base','')).strip().rstrip('/')
        model=str(m.get('model','')).strip()
        u=urlsplit(base)
        if (u.scheme!='https' or not u.hostname or u.username is not None or u.query or u.fragment
            or '\\' in base or base.endswith('/chat/completions') or not model or len(model)>200):
            raise ValueError('请填写 HTTPS 基础地址和模型名，不含认证信息、查询参数或 /chat/completions')
        key=str(m.get('key') or '').strip() or (_key if base==_settings['base'] else '')
        if not key or not key.isascii() or not key.isprintable() or key in base or key in model:
            raise ValueError('请填写对应的 API Key。更换地址时须重新输入')
        cfg=dict(base=base,model=model,timeout=int(m.get('timeout',90)),limit=int(m.get('limit',0)),
                 input_price=float(m.get('input_price',0)),output_price=float(m.get('output_price',0)))
        if not 5<=cfg['timeout']<=600 or cfg['limit']<0 or not all(0<=cfg[k]<1e9 for k in ('input_price','output_price')):
            raise ValueError('超时范围 5–600 秒，预算和价格须非负')
        tmp=_file.with_suffix('.tmp')
        tmp.write_text(json.dumps(cfg),encoding='utf8')
        tmp.replace(_file)
        _settings,_key=cfg,key

def chat(system,user,max_tokens=2048,temperature=.7,*,diagnostics=None,on_piece=None,purpose='decision',**ignored):
    with _lock:
        if not ready():
            raise RuntimeError('请在设置中保存模型与本次运行的 Key')
        if stopped and purpose!="test":raise RuntimeError("已停止前瞻任务")
        cfg=_settings
        if cfg['limit'] and _usage['calls']>=cfg['limit']:
            raise RuntimeError('本次服务启动的调用预算已用完')
        _usage['calls']+=1
        n=_usage['calls']
        meta=dict(at=time.time_ns()//1000000,model=cfg['model'],host=urlsplit(cfg['base']).hostname,
                  attempt=n,purpose=purpose,status='started')
        record(meta.copy())
        data=dict(model=cfg['model'],messages=[dict(role='system',content=system),dict(role='user',content=user)],
                  temperature=temperature,stream=False)
        if max_tokens:
            data['max_tokens']=max_tokens
        error='网络或返回格式异常'
        try:
            with httpx.Client(timeout=cfg['timeout'],trust_env=False,follow_redirects=False) as client:
                r=client.post(cfg['base']+'/chat/completions',json=data,headers={'Authorization':'Bearer '+_key})
            if r.status_code!=200:
                error='HTTP '+str(r.status_code)
                raise ValueError()
            body=r.json()
            choice=body['choices'][0]
            text=choice['message']['content']
            if not isinstance(text,str) or not text.strip():
                raise ValueError()
            text=text.replace(_key,'[REDACTED]')
            usage=body.get('usage') or {}
            a,b=int(usage.get('prompt_tokens',0)),int(usage.get('completion_tokens',0))
            if min(a,b)<0:
                raise ValueError()
            cost=(a*cfg['input_price']+b*cfg['output_price'])/1e6
            _usage['input']+=a
            _usage['output']+=b
            _usage['cost']+=cost
            if not a+b:
                _usage['unknown']+=1
        except Exception:
            _usage['unknown']+=1
            record(dict(meta,status='failed',reason=error))
            raise RuntimeError('模型请求失败 · '+error) from None
        record(dict(meta,status='ok',input=a,output=b,cost=cost))
        if diagnostics is not None:
            diagnostics.update(content_chars=len(text),termination='complete',finish_reason='stop')
        if on_piece:
            on_piece(text,'content')
        return text,dict(prompt_tokens=a,completion_tokens=b)

def chat_stream(*args,**kwargs):
    return chat(*args,**kwargs)
def extract_json(text: str) -> dict:
    """从可能混有思考的正文里截第一个 { 到最后一个 }，解析为 dict。
    容忍末尾被 max_tokens 截断：尝试补齐引号/括号再解析。"""
    if not text:
        raise ValueError("模型返回空内容")
    s = text.find("{")
    if s == -1:
        raise ValueError(f"输出里找不到 JSON:\n{text[:300]}")
    e = text.rfind("}")
    frag = text[s:e + 1] if e > s else text[s:]
    frag = frag.replace("```json", "").replace("```", "")
    for candidate in (frag, _repair(frag)):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError(f"JSON 解析失败:\n{text[:300]}")


def _repair(frag: str) -> str:
    """对被截断的 JSON 做最小修补：闭合未结束的字符串和花括号。"""
    f = frag.rstrip().rstrip(",")
    # 奇数个未转义引号 -> 补一个
    if f.count('"') % 2 == 1:
        f += '"'
    # 补足花括号
    opens = f.count("{") - f.count("}")
    if opens > 0:
        f += "}" * opens
    return f


