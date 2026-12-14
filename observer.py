"""One-way event adapters for sanitized dict copies. Never imports upstream code."""
from hashlib import sha256
import json

def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()

def observe_episode(emit,episode):
    # Pass an immutable post-decision copy. No translation into executable orders.
    eid=episode['episode_id']
    for step in episode['steps']:
        if 'decision' in step:
            emit('signal',dict(episode=eid,raw=step))
    emit('evolution',dict(episode=eid,outcome=episode['outcome'],snapshot=episode))
    if episode.get('result_R') is not None:
        emit('software',dict(episode=eid,R=str(episode['result_R']),gross_R=str(episode.get('gross_R'))))

def observe_cards(emit,before,after,reason):
    # Snapshot the active cards immediately before and after EACH mutation.
    def indexed(rows):
        table={c['card_id']:c for c in rows}
        if len(table)!=len(rows):
            raise ValueError('duplicate card')
        return table
    a,b=indexed(before),indexed(after)
    for key in sorted(set(a)|set(b)):
        if a.get(key)==b.get(key):
            continue
        op='add' if key not in a else 'drop' if key not in b else 'replace'
        emit('card',dict(operation=op,card_id=key,before=digest(a[key]) if key in a else None,
                         content=b.get(key),reason=reason))
