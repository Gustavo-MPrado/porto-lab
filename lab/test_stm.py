import threading, time, uuid
import pandas as pd
from stm import append_turn, get_context, set_slot, k, SESSION_TTL
from common import RS

# 1. Bytes reais por sessão: reproduz um dia do dataset no Valkey
t = pd.read_parquet("data/turns.parquet")
s = pd.read_parquet("data/sessions.parquet")[["session_id", "channel"]]
day = t.merge(s, on="session_id")
day = day[day.ts.dt.date == day.ts.dt.date.min()]
n = day.session_id.nunique()

before = RS.info("memory")["used_memory"]
t0 = time.perf_counter()
for r in day.itertuples():
    append_turn(r.customer_id, r.session_id, r.role, r.text, r.channel)
secs = time.perf_counter() - t0
after = RS.info("memory")["used_memory"]

medido = (after - before) / n
bruto = day.groupby("session_id").text.apply(lambda x: x.str.len().sum()).mean()
print(f"1. {n} sessões, {len(day)} turnos em {secs:.0f} s ({len(day) / secs:.0f} escritas/s)")
print(f"   Memória medida: {medido:.0f} B/sessão | texto bruto: {bruto:.0f} B | overhead {medido / bruto:.1f}x")

r0 = day.iloc[0]
for kind in ("turns", "state"):
    print(f"   MEMORY USAGE {kind}: {RS.memory_usage(k(r0.customer_id, r0.session_id, kind))} B")

# 2. Omnicanal: mesmo cliente, dois canais
cid, sid = "C-OMNI", str(uuid.uuid4())
append_turn(cid, sid, "user", "Bati o carro, como abro o sinistro?", "whatsapp")
append_turn(cid, sid, "assistant", "Vou abrir o sinistro para você.", "whatsapp")
append_turn(cid, sid, "user", "Oi, falei com vocês no WhatsApp agora há pouco", "voz")
ctx = get_context(cid, sid)
print(f"2. Omnicanal: {len(ctx['turns'])} turnos | último canal: {ctx['state']['last_channel']}")

# 3. Concorrência: dois canais tentam gravar o mesmo slot com a mesma versão
RS.hset(k(cid, sid, "state"), "version", 0)
results = {}
def worker(canal, placa):
    results[canal] = set_slot(cid, sid, "placa", placa, expected_version=0)
threads = [threading.Thread(target=worker, args=a) for a in [("whatsapp", "ABC1D23"), ("voz", "XYZ9K88")]]
[th.start() for th in threads]; [th.join() for th in threads]
print(f"3. Concorrência: {results} | valor final: {RS.hget(k(cid, sid, 'state'), 'placa')}")

# 4. TTL deslizante
time.sleep(3)
print(f"4. TTL antes da nova mensagem: {RS.ttl(k(cid, sid, 'turns'))} s", end=" | ")
append_turn(cid, sid, "user", "Ainda está aí?", "voz")
print(f"depois: {RS.ttl(k(cid, sid, 'turns'))} s (máximo {SESSION_TTL})")