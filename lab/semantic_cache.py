import hashlib
from common import R, DIM

THRESHOLD = 0.93

def setup():
    try:
        R.execute_command("FT.CREATE", "idx:scache", "ON", "HASH", "PREFIX", "1", "sc:",
            "SCHEMA", "intent", "TAG", "embedding", "VECTOR", "HNSW", "6",
            "TYPE", "FLOAT32", "DIM", str(DIM), "DISTANCE_METRIC", "COSINE")
    except Exception as e:
        print("valkey:", e)

def lookup(q, intent):
    """Devolve (resposta ou None, similaridade do vizinho mais próximo)."""
    res = R.execute_command("FT.SEARCH", "idx:scache",
        f"(@intent:{{{intent}}})=>[KNN 1 @embedding $v]",
        "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
    if res[0] == 0:
        return None, 0.0
    f = dict(zip(res[2][::2], res[2][1::2]))
    sim = 1 - float(next(v for kk, v in f.items() if kk.endswith(b"score")))
    return (f[b"answer"].decode() if sim >= THRESHOLD else None), sim

def store(question, intent, answer, q, ttl=86400):
    key = "sc:" + hashlib.sha1(question.encode()).hexdigest()
    R.hset(key, mapping={"intent": intent, "question": question,
                         "answer": answer, "embedding": q.tobytes()})
    R.expire(key, ttl)