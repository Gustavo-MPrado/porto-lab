import time
from common import R, pg, os_client, embed

def qv(text):
    """Embedding da pergunta (uma chamada ao Bedrock)."""
    return embed([text])[0]

def score(sim, created_at, importance, half_life_days=90, w=(0.6, 0.25, 0.15)):
    recency = 0.5 ** (((time.time() - created_at) / 86400) / half_life_days)
    return w[0] * sim + w[1] * recency + w[2] * importance

def search_pg(cid, q, text=None, k=5, candidates=20, iterative=True, ef=40):
    c = pg()
    c.execute(f"SET hnsw.ef_search = {int(ef)}")
    c.execute(f"SET hnsw.iterative_scan = {'relaxed_order' if iterative else 'off'}")
    rows = c.execute("""SELECT content, 1 - (embedding <=> %s), extract(epoch FROM created_at), importance
        FROM memories
        WHERE customer_id = %s AND (expires_at IS NULL OR expires_at > now())
        ORDER BY embedding <=> %s LIMIT %s""", (q, cid, q, candidates)).fetchall()
    ranked = [(r[0], score(float(r[1]), float(r[2]), float(r[3]))) for r in rows]
    return sorted(ranked, key=lambda x: -x[1])[:k]

def rrf(result_lists, c=60):
    scores, docs = {}, {}
    for hits in result_lists:
        for rank, h in enumerate(hits):
            scores[h["_id"]] = scores.get(h["_id"], 0) + 1 / (c + rank + 1)
            docs[h["_id"]] = h["_source"]["content"]
    return [(docs[i], s) for i, s in sorted(scores.items(), key=lambda x: -x[1])]

def search_os(cid, q, text=None, k=5, candidates=20):
    OS, flt = os_client(), {"term": {"customer_id": cid}}
    knn = OS.search(index="memories", body={"size": candidates, "_source": ["content"],
        "query": {"knn": {"embedding": {"vector": q.tolist(), "k": candidates, "filter": flt}}}})["hits"]["hits"]
    lists = [knn]
    if text:
        lists.append(OS.search(index="memories", body={"size": candidates, "_source": ["content"],
            "query": {"bool": {"filter": [flt], "must": [{"match": {"content": text}}]}}})["hits"]["hits"])
    return rrf(lists)[:k]

def search_valkey(cid, q, text=None, k=5):
    res = R.execute_command("FT.SEARCH", "idx:ltm",
        f"(@customer_id:{{{cid}}})=>[KNN {k} @embedding $v]",
        "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
    out = []
    for i in range(1, len(res), 2):
        f = dict(zip(res[i + 1][::2], res[i + 1][1::2]))
        dist = next(v for kk, v in f.items() if kk.endswith(b"score"))
        out.append((f[b"content"].decode(), 1 - float(dist)))
    return out