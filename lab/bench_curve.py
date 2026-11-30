import time, numpy as np
from bench import Q, QC, run, R, pg, os_client

def pg_ef(ef):
    def fn(q, c):
        conn = pg()
        conn.execute(f"SET hnsw.ef_search = {ef}")
        return [r[0] for r in conn.execute(
            "SELECT id FROM bench ORDER BY embedding <=> %s LIMIT 10", (q,)).fetchall()]
    return fn

def vk_ef(ef):
    def fn(q, c):
        res = R.execute_command("FT.SEARCH", "idx:bench",
            f"*=>[KNN 10 @embedding $v EF_RUNTIME {ef}]",
            "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
        return [int(key.split(b":")[1]) for key in res[1::2]]
    return fn

def os_ef(ef):
    def fn(q, c):
        hits = os_client().search(index="bench", body={"size": 10, "_source": False,
            "query": {"knn": {"embedding": {"vector": q.tolist(), "k": 10,
                                            "method_parameters": {"ef_search": ef}}}}})["hits"]["hits"]
        return [int(h["_id"]) for h in hits]
    return fn

for name, factory in [("pgvector", pg_ef), ("valkey", vk_ef), ("opensearch", os_ef)]:
    for q in Q[:20]:                          # aquecimento: carrega o índice na memória
        factory(100)(q, None)
    print(f"\n=== {name} ===", flush=True)
    for ef in (10, 40, 100, 200):
        run(f"{name} ef={ef}", factory(ef), filtered=False)