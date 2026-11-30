import sys, time, numpy as np
from opensearchpy import helpers
from common import R, pg, os_client, DIM

rng = np.random.default_rng(0)
N, NQ, NC = 50_000, 100, 5_000
def norm(a): return (a / np.linalg.norm(a, axis=1, keepdims=True)).astype(np.float32)
centers = rng.normal(size=(500, DIM))
X = norm(centers[rng.integers(0, 500, N)] + 0.3 * rng.normal(size=(N, DIM)))
CUST = np.array([f"B{c:04d}" for c in rng.integers(0, NC, N)])   # ~10 vetores por cliente
QI = rng.integers(0, N, NQ)
Q = norm(X[QI] + 0.1 * rng.normal(size=(NQ, DIM)))
QC = CUST[QI]

def load_valkey():
    t0 = time.perf_counter()
    m0 = R.info("memory")["used_memory"]
    pipe = R.pipeline(transaction=False)
    for i, v in enumerate(X):
        pipe.hset(f"bench:{i}", mapping={"cust": CUST[i], "embedding": v.tobytes()})
        if i % 2000 == 0: pipe.execute()
    pipe.execute()
    R.execute_command("FT.CREATE", "idx:bench", "ON", "HASH", "PREFIX", "1", "bench:",
        "SCHEMA", "cust", "TAG", "embedding", "VECTOR", "HNSW", "10", "TYPE", "FLOAT32",
        "DIM", str(DIM), "DISTANCE_METRIC", "COSINE", "M", "16", "EF_CONSTRUCTION", "128")
    time.sleep(30)                                  # aguarda a construção do índice em segundo plano
    print(f"valkey:     {(R.info('memory')['used_memory'] - m0) / N:6.0f} bytes/vetor | "
          f"carga {time.perf_counter() - t0:.0f} s", flush=True)

def load_pg():
    t0 = time.perf_counter()
    c = pg()
    c.execute(f"CREATE TABLE IF NOT EXISTS bench (id int PRIMARY KEY, cust text, embedding vector({DIM}))")
    with c.cursor().copy("COPY bench (id, cust, embedding) FROM STDIN") as cp:
        for i, v in enumerate(X):
            cp.write_row((i, CUST[i], "[" + ",".join(map(str, v)) + "]"))
    c.execute("CREATE INDEX IF NOT EXISTS bench_hnsw ON bench USING hnsw "
              "(embedding vector_cosine_ops) WITH (m = 16, ef_construction = 128)")
    idx = c.execute("SELECT pg_relation_size('bench_hnsw')").fetchone()[0]
    tab = c.execute("SELECT pg_relation_size('bench')").fetchone()[0]
    print(f"pgvector:   {idx / N:6.0f} bytes/vetor (índice) + {tab / N:.0f} (tabela) | "
          f"carga + índice {time.perf_counter() - t0:.0f} s", flush=True)

def load_os():
    t0 = time.perf_counter()
    OS = os_client()
    if OS.indices.exists(index="bench"):             # remove a carga parcial anterior
        OS.indices.delete(index="bench")
    OS.indices.create(index="bench", body={
        "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0,
                               "refresh_interval": "-1"}},          # sem refresh durante a carga
        "mappings": {"properties": {"cust": {"type": "keyword"},
            "embedding": {"type": "knn_vector", "dimension": DIM,
                "method": {"name": "hnsw", "engine": "faiss", "space_type": "innerproduct",
                           "parameters": {"m": 16, "ef_construction": 128}}}}}})
    ok, _ = helpers.bulk(OS,
        ({"_index": "bench", "_id": i, "cust": CUST[i], "embedding": v.tolist()} for i, v in enumerate(X)),
        chunk_size=200,                 # lotes menores (~1,2 MB)
        max_retries=10,                 # tenta de novo quando recebe 429
        initial_backoff=2,              # espera 2 s, 4 s, 8 s... entre tentativas
        max_backoff=60,
        request_timeout=120)
    OS.indices.put_settings(index="bench", body={"index": {"refresh_interval": "1s"}})
    OS.indices.refresh(index="bench")
    print(f"opensearch: {ok} documentos em {time.perf_counter() - t0:.0f} s "
          f"(memória do grafo em _plugins/_knn/stats)", flush=True)

def truth(q, c):
    """Resposta exata por força bruta: os 10 vetores mais parecidos (com ou sem filtro)."""
    if c is None:
        return set(np.argsort(-(X @ q))[:10].tolist())
    idx = np.where(CUST == c)[0]
    return set(idx[np.argsort(-(X[idx] @ q))[:10]].tolist())

def run(name, fn, filtered):
    lat, rec, got = [], [], []
    for q, c in zip(Q, QC):
        c = c if filtered else None
        t = time.perf_counter(); ids = fn(q, c); lat.append((time.perf_counter() - t) * 1000)
        tr = truth(q, c)
        rec.append(len(tr & set(ids)) / len(tr)); got.append(len(ids))
    print(f"{name:28s} p50 {np.percentile(lat, 50):6.1f} ms | p95 {np.percentile(lat, 95):6.1f} ms"
          f" | recall@10 {np.mean(rec):.3f} | resultados {np.mean(got):.1f}", flush=True)

def pg_fn(iterative):
    def fn(q, c):
        conn = pg()
        conn.execute("SET hnsw.ef_search = 40")
        conn.execute(f"SET hnsw.iterative_scan = {'relaxed_order' if iterative else 'off'}")
        if c:
            rows = conn.execute("SELECT id FROM bench WHERE cust = %s ORDER BY embedding <=> %s LIMIT 10", (c, q))
        else:
            rows = conn.execute("SELECT id FROM bench ORDER BY embedding <=> %s LIMIT 10", (q,))
        return [r[0] for r in rows.fetchall()]
    return fn

def os_fn(q, c):
    knn = {"vector": q.tolist(), "k": 10}
    if c: knn["filter"] = {"term": {"cust": c}}
    hits = os_client().search(index="bench", body={"size": 10, "_source": False,
                              "query": {"knn": {"embedding": knn}}})["hits"]["hits"]
    return [int(h["_id"]) for h in hits]

def vk_fn(q, c):
    query = f"(@cust:{{{c}}})=>[KNN 10 @embedding $v]" if c else "*=>[KNN 10 @embedding $v]"
    res = R.execute_command("FT.SEARCH", "idx:bench", query, "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
    return [int(key.split(b":")[1]) for key in res[1::2]]

def measure():
    for filtered in (False, True):
        print(f"\n=== {'COM filtro por cliente' if filtered else 'SEM filtro'} ===", flush=True)
        run("pgvector (iterative off)", pg_fn(False), filtered)
        run("pgvector (iterative on)", pg_fn(True), filtered)
        run("opensearch", os_fn, filtered)
        run("valkey", vk_fn, filtered)

if __name__ == "__main__":
    # uso: bench.py           -> carrega os 3 bancos e mede
    #      bench.py os        -> carrega só o OpenSearch e mede
    #      bench.py run       -> só mede (tudo já carregado)
    modo = sys.argv[1] if len(sys.argv) > 1 else "all"
    if modo == "all":
        load_valkey(); load_pg(); load_os()
    elif modo == "os":
        load_os()
    measure()