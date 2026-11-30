import time, numpy as np
from common import pg
from retrieve import qv, search_pg, search_os, search_valkey

STORES = [("pgvector", search_pg), ("opensearch", search_os), ("valkey", search_valkey)]

with pg() as c:
    custs = [r[0] for r in c.execute("""SELECT customer_id FROM memories
        GROUP BY 1 ORDER BY count(*) DESC LIMIT 2""").fetchall()]

# 1. Mesma pergunta nos três stores
for cid in custs:
    for text in ["Como está o meu sinistro?", "Como prefiro receber o boleto?"]:
        q = qv(text)
        print(f"\n=== {cid} | {text}")
        for name, fn in STORES:
            for content, s in fn(cid, q, text, k=3):
                print(f"  {name:10s} {s:.3f}  {content[:70]}")

# 2. Latência só do banco (vetor já calculado)
text = "Como está o meu sinistro?"
q, cid = qv(text), custs[0]
print("\nLatência (30 consultas, vetor pronto):")
for name, fn in STORES:
    lat = []
    for _ in range(30):
        t = time.perf_counter(); fn(cid, q, text, k=5); lat.append((time.perf_counter() - t) * 1000)
    print(f"  {name:10s} p50 {np.percentile(lat, 50):6.1f} ms | p95 {np.percentile(lat, 95):6.1f} ms")

# 3. Latência do embedding da pergunta (Bedrock)
lat = []
for _ in range(10):
    t = time.perf_counter(); qv(text); lat.append((time.perf_counter() - t) * 1000)
print(f"  {'embedding':10s} p50 {np.percentile(lat, 50):6.1f} ms | p95 {np.percentile(lat, 95):6.1f} ms")

# 4. Como o PostgreSQL decidiu executar a busca filtrada
with pg() as c:
    plan = c.execute("""EXPLAIN SELECT id FROM memories WHERE customer_id = %s
        ORDER BY embedding <=> %s LIMIT 20""", (cid, q)).fetchall()
print("\nPlano do PostgreSQL:")
for row in plan:
    print("  ", row[0])