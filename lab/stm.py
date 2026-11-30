import time, redis
from common import RS

SESSION_TTL = 1800        # 30 min de inatividade
MAX_TURNS = 40            # janela bruta; o que sai daqui vira resumo (Passo 4)

def k(cid, sid, kind):
    return f"stm:{{{cid}}}:{sid}:{kind}"      # -> stm:{C000123}:<sid>:turns

def append_turn(cid, sid, role, text, channel):
    pipe = RS.pipeline(transaction=True)                   # MULTI/EXEC
    pipe.xadd(k(cid, sid, "turns"), {"role": role, "text": text, "channel": channel},
              maxlen=MAX_TURNS, approximate=True)
    pipe.hset(k(cid, sid, "state"), mapping={"last_channel": channel, "updated_at": time.time()})
    pipe.hincrby(k(cid, sid, "state"), "turn_count", 1)
    for kind in ("turns", "state", "summary"):
        pipe.expire(k(cid, sid, kind), SESSION_TTL)        # TTL deslizante
    pipe.sadd(f"idx:{{{cid}}}:sessions", sid)              # índice para o expurgo LGPD
    pipe.execute()

def get_context(cid, sid, last_n=10):
    turns = RS.xrevrange(k(cid, sid, "turns"), count=last_n)[::-1]
    return {"summary": RS.get(k(cid, sid, "summary")) or "",
            "state": RS.hgetall(k(cid, sid, "state")),
            "turns": [f"{f['role']}: {f['text']}" for _, f in turns]}

def set_slot(cid, sid, slot, value, expected_version):
    """Controle otimista: falha se outro canal mudou o estado antes."""
    key = k(cid, sid, "state")
    with RS.pipeline() as pipe:
        while True:
            try:
                pipe.watch(key)
                if int(pipe.hget(key, "version") or 0) != expected_version:
                    pipe.unwatch()
                    return False
                pipe.multi()
                pipe.hset(key, mapping={slot: value, "version": expected_version + 1})
                pipe.execute()
                return True
            except redis.WatchError:
                continue