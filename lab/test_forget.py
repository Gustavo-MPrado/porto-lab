import glob, json
from common import R, RR, pg, os_client
from retrieve import qv, search_pg, search_os, search_valkey
from forget import forget_customer, expire_job

c = pg()

def contar(cid):
    sids = [s.decode() for s in R.smembers(f"idx:{{{cid}}}:sessions")]
    return {
        "pgvector": c.execute("SELECT count(*) FROM memories WHERE customer_id = %s", (cid,)).fetchone()[0],
        "opensearch": os_client().count(index="memories",
                                        body={"query": {"term": {"customer_id": cid}}})["count"],
        "valkey_ltm": R.scard(f"idx:{{{cid}}}:ltm"),
        "valkey_stm_sessoes": sum(R.exists(f"stm:{{{cid}}}:{s}:turns") for s in sids),
        "replica": RR.exists(f"idx:{{{cid}}}:ltm"),
    }

# ---------- 1. Direito à eliminação ----------
cid = c.execute("SELECT customer_id FROM memories GROUP BY 1 ORDER BY count(*) DESC LIMIT 1").fetchone()[0]
print(f"=== 1. Expurgo do cliente {cid} ===")
print("Antes:  ", contar(cid))
print("Expurgo:", forget_customer(cid))
print("Depois: ", contar(cid))

q = qv("Como está o meu sinistro?")
print("Buscas após o expurgo:", {
    "pgvector": len(search_pg(cid, q)),
    "opensearch": len(search_os(cid, q, "sinistro")),
    "valkey": len(search_valkey(cid, q))})

restos = sum(cid in line for f in glob.glob("data/canonical_*.jsonl") for line in open(f))
print("Histórico canônico com o ID original:", restos)
print("Última linha da auditoria:", open("data/forget_audit.jsonl").read().splitlines()[-1])

# ---------- 2. Retenção automática ----------
cid2 = c.execute("SELECT customer_id FROM memories GROUP BY 1 ORDER BY count(*) DESC LIMIT 1").fetchone()[0]
print(f"\n=== 2. Retenção: memórias do cliente {cid2} vencem ===")
print("Antes:  ", contar(cid2))
c.execute("UPDATE memories SET expires_at = now() - interval '1 day' WHERE customer_id = %s", (cid2,))
print("expire_job removeu:", expire_job(), "memórias")
print("Depois: ", contar(cid2))