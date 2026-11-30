import glob, hashlib, json, time
from common import R, pg, os_client

def forget_customer(cid, reason="pedido_titular"):
    """Direito à eliminação (LGPD art. 18): apaga a memória do agente e pseudonimiza o histórico."""
    report = {}
    # Valkey: usa os índices por cliente (nunca SCAN no keyspace inteiro em produção)
    sids = [s.decode() for s in R.smembers(f"idx:{{{cid}}}:sessions")]
    mids = [m.decode() for m in R.smembers(f"idx:{{{cid}}}:ltm")]
    keys = [f"stm:{{{cid}}}:{s}:{kind}" for s in sids for kind in ("turns", "state", "summary")]
    keys += [f"ltm:{{{cid}}}:{m}" for m in mids]
    keys += [f"idx:{{{cid}}}:sessions", f"idx:{{{cid}}}:ltm"]
    report["valkey_chaves"] = R.unlink(*keys)          # mesmo slot (hash tag): funciona em cluster mode
    report["pgvector"] = pg().execute("DELETE FROM memories WHERE customer_id = %s", (cid,)).rowcount
    report["opensearch"] = os_client().delete_by_query(index="memories", refresh=True,
        body={"query": {"term": {"customer_id": cid}}})["deleted"]
    # Histórico canônico: pseudonimiza (a guarda legal pode impedir a exclusão)
    h = hashlib.sha256(cid.encode()).hexdigest()[:16]
    pseud = 0
    for path in glob.glob("data/canonical_*.jsonl"):
        rows = [json.loads(line) for line in open(path)]
        for r in rows:
            if r["customer_id"] == cid:
                r["customer_id"] = f"anon:{h}"
                pseud += 1
        with open(path, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
    report["canonico_pseudonimizado"] = pseud
    # Trilha de auditoria: registra o atendimento do pedido sem guardar o ID original
    with open("data/forget_audit.jsonl", "a") as f:
        f.write(json.dumps({"subject": f"anon:{h}", "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "reason": reason, **report}) + "\n")
    return report

def expire_job():
    """Rodar diariamente: remove memórias de longo prazo vencidas (retenção do Passo 12)."""
    gone = pg().execute("DELETE FROM memories WHERE expires_at < now() RETURNING id, customer_id").fetchall()
    for mid, cid in gone:
        R.unlink(f"ltm:{{{cid}}}:{mid}")
        R.srem(f"idx:{{{cid}}}:ltm", str(mid))
        os_client().delete(index="memories", id=str(mid), ignore=[404])
    os_client().indices.refresh(index="memories")
    return len(gone)