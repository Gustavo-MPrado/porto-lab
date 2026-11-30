import json, random, time
from common import RS

CALLS = {"api": 0}

def fake_policy_api(policy_id):            # simula um sistema legado lento
    CALLS["api"] += 1
    time.sleep(0.4)
    return {"policy_id": policy_id, "status": "ativa", "produto": "Auto", "franquia": 3500}

def get_policy(policy_id, ttl=300):
    key = f"cache:policy:{policy_id}"
    if (hit := RS.get(key)) is not None:
        return json.loads(hit), "HIT"
    lock = f"lock:{key}"
    if RS.set(lock, "1", nx=True, px=2000):        # só um worker recalcula
        try:
            data = fake_policy_api(policy_id)
            RS.set(key, json.dumps(data), ex=ttl + random.randint(0, ttl // 10))  # jitter
            return data, "MISS"
        finally:
            RS.delete(lock)
    time.sleep(0.05)                                 # outro worker está recalculando
    return get_policy(policy_id, ttl)

def allow_request(customer_id, limit=20, window=60):   # rate limit por janela fixa
    key = f"rl:{customer_id}:{int(time.time() // window)}"
    pipe = RS.pipeline()
    pipe.incr(key)
    pipe.expire(key, window)
    count, _ = pipe.execute()
    return count <= limit