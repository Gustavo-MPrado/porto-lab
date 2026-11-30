import json, re, time, uuid
from common import R, RS, pg, os_client, embed, llm, DIM
from pii import mask
from stm import k, get_context, SESSION_TTL

def setup():
    c = pg()
    c.execute(f"""CREATE TABLE IF NOT EXISTS memories (
        id uuid PRIMARY KEY, customer_id text NOT NULL, kind text NOT NULL,
        content text NOT NULL, embedding vector({DIM}) NOT NULL,
        embed_model text DEFAULT 'titan-embed-text-v2-{DIM}',
        importance real DEFAULT 0.5, created_at timestamptz DEFAULT now(),
        last_access timestamptz DEFAULT now(), expires_at timestamptz,
        source_session text, legal_basis text DEFAULT 'execucao_contrato')""")
    c.execute("""CREATE INDEX IF NOT EXISTS memories_hnsw ON memories
        USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)""")
    c.execute("CREATE INDEX IF NOT EXISTS memories_cust ON memories (customer_id, created_at DESC)")
    OS = os_client()
    if not OS.indices.exists(index="memories"):
        OS.indices.create(index="memories", body={
            "settings": {"index": {"knn": True}},
            "mappings": {"properties": {
                "customer_id": {"type": "keyword"}, "kind": {"type": "keyword"},
                "content": {"type": "text", "analyzer": "brazilian"},
                "importance": {"type": "float"}, "created_at": {"type": "date"},
                "embedding": {"type": "knn_vector", "dimension": DIM, "method": {
                    "name": "hnsw", "engine": "faiss", "space_type": "innerproduct",
                    "parameters": {"m": 16, "ef_construction": 128}}}}}})
    try:
        R.execute_command("FT.CREATE", "idx:ltm", "ON", "HASH", "PREFIX", "1", "ltm:",
            "SCHEMA", "customer_id", "TAG", "kind", "TAG", "importance", "NUMERIC",
            "created_at", "NUMERIC", "embedding", "VECTOR", "HNSW", "6",
            "TYPE", "FLOAT32", "DIM", str(DIM), "DISTANCE_METRIC", "COSINE")
    except Exception as e:
        print("valkey:", e)
    print("setup ok")

def write_memory(cid, kind, content, importance, sid, days=365):
    content, _ = mask(content)
    vec = embed([content])[0]
    c = pg()
    row = c.execute("""SELECT id, 1 - (embedding <=> %s) FROM memories
        WHERE customer_id = %s ORDER BY embedding <=> %s LIMIT 1""", (vec, cid, vec)).fetchone()
    if row and row[1] > 0.92:
        c.execute("""UPDATE memories SET content = %s, last_access = now(),
            importance = GREATEST(importance, %s) WHERE id = %s""", (content, importance, row[0]))
        return "updated"
    mid = uuid.uuid4()
    c.execute("""INSERT INTO memories (id, customer_id, kind, content, embedding,
        importance, expires_at, source_session)
        VALUES (%s, %s, %s, %s, %s, %s, now() + make_interval(days => %s), %s)""",
        (mid, cid, kind, content, vec, importance, days, sid))
    ts = time.time()
    os_client().index(index="memories", id=str(mid), body={"customer_id": cid, "kind": kind,
        "content": content, "importance": importance, "created_at": int(ts * 1000),
        "embedding": vec.tolist()})
    key = f"ltm:{{{cid}}}:{mid}"
    R.hset(key, mapping={"customer_id": cid, "kind": kind, "content": content,
        "importance": importance, "created_at": ts, "embedding": vec.tobytes()})
    R.expire(key, days * 86400)
    R.sadd(f"idx:{{{cid}}}:ltm", str(mid))
    return "inserted"

EXTRACT = """Você extrai memórias de longo prazo SOBRE O CLIENTE a partir de um atendimento de seguros.
Data do atendimento: <DATA>.
Responda SOMENTE com JSON válido:
{"memories": [{"kind": "fato|preferencia|episodio", "content": "...", "importance": 0.0, "ttl_days": 0}]}

Tipos:
- fato: característica ESTÁVEL do cliente ou da apólice (ex.: "Tem dois filhos que dirigem o carro segurado").
- preferencia: como o cliente gosta de ser atendido (ex.: "Prefere receber boletos por e-mail").
- episodio: UM resumo do que aconteceu e como terminou, com a data absoluta (ex.: "Em 05/11/2026 abriu sinistro de colisão; guincho enviado; aguarda vistoria").

Regras:
1. Nunca registre ações do assistente ou do sistema (protocolos enviados, dados a confirmar).
2. Nunca use tempo relativo (hoje, ontem, amanhã): converta para data absoluta usando a data do atendimento.
3. Não repita a mesma informação em tipos diferentes.
4. importance: 0.9 = muda como atender (preferência explícita, sinistro aberto); 0.5 = contexto útil; 0.2 = detalhe menor. Use a escala inteira.
5. ttl_days: por quanto tempo a memória é verdadeira (preferência: 365; sinistro em andamento: 90; boleto: 30).
6. Nunca inclua CPF, placa, telefone ou e-mail. No máximo 4 itens; se nada for útil, retorne {"memories": []}.

Conversa:
<CONVERSA>"""

def parse_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}

def end_session(cid, sid, date_str=None):
    turns = [f"{f[b'role'].decode()}: {f[b'text'].decode()}"
             for _, f in R.xrange(k(cid, sid, "turns"))]
    conv, _ = mask("\n".join(turns))
    prompt = EXTRACT.replace("<DATA>", date_str or time.strftime("%d/%m/%Y")).replace("<CONVERSA>", conv)
    txt, usage = llm(prompt, max_tokens=800)
    items = parse_json(txt).get("memories", [])
    results = [write_memory(cid, m.get("kind", "fato"), m["content"],
                            float(m.get("importance", 0.5)), sid,
                            days=max(1, min(int(m.get("ttl_days", 365)), 365)))
               for m in items if m.get("content")]
    with open(f"data/canonical_{time.strftime('%Y%m%d')}.jsonl", "a") as f:
        f.write(json.dumps({"customer_id": cid, "session_id": sid, "turns": turns}) + "\n")
    return results, usage, len(items) == 0 and bool(txt.strip())

def maybe_summarize(cid, sid, every=10):
    count = int(RS.hget(k(cid, sid, "state"), "turn_count") or 0)
    if count == 0 or count % every:
        return
    ctx = get_context(cid, sid, last_n=every)
    prompt = (f"Resumo anterior: {ctx['summary']}\nNovos turnos:\n" + "\n".join(ctx["turns"]) +
              "\nAtualize o resumo em até 5 linhas: pendências, decisões e dados do caso, sem CPF ou placa.")
    RS.set(k(cid, sid, "summary"), mask(llm(prompt)[0])[0], ex=SESSION_TTL)