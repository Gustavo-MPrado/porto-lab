import time
import pandas as pd
from stm import append_turn, k
from ltm import setup, end_session
from common import RS

setup()
s = pd.read_parquet("data/sessions.parquet")
t = pd.read_parquet("data/turns.parquet")

# Clientes recorrentes (3+ sessões), sessões dos últimos dias
freq = s.customer_id.value_counts()
recorrentes = freq[freq >= 3].index
amostra = (s[s.customer_id.isin(recorrentes) & (s.started_at.dt.day >= 5)]
           .sort_values("started_at").head(60))

stats = {"inserted": 0, "updated": 0, "falhas_json": 0, "in": 0, "out": 0}
t0 = time.perf_counter()
for sess in amostra.itertuples():
    # Limpa o curto prazo da sessão antes de reproduzir os turnos
    RS.delete(k(sess.customer_id, sess.session_id, "turns"), k(sess.customer_id, sess.session_id, "state"))
    for r in t[t.session_id == sess.session_id].itertuples():
        append_turn(r.customer_id, r.session_id, r.role, r.text, sess.channel)

    # v2: passa a data real da sessão, para o LLM converter "hoje/ontem" em data absoluta
    results, usage, falhou = end_session(sess.customer_id, sess.session_id,
                                         sess.started_at.strftime("%d/%m/%Y"))
    for x in results:
        stats[x] += 1
    stats["falhas_json"] += falhou
    stats["in"] += usage["inputTokens"]
    stats["out"] += usage["outputTokens"]
    print(".", end="", flush=True)

n = len(amostra)
total = stats["inserted"] + stats["updated"]
print(f"\n{n} sessões em {time.perf_counter() - t0:.0f} s | {stats}")
print(f"Memórias por sessão: {total / n:.1f} | deduplicadas: {stats['updated'] / max(total, 1):.0%}")
print(f"Tokens por sessão: {stats['in'] / n:.0f} entrada, {stats['out'] / n:.0f} saída")