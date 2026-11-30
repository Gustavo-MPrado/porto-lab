import time
from concurrent.futures import ThreadPoolExecutor
from tech_cache import get_policy, allow_request, CALLS
from common import RS

RS.delete("cache:policy:AP-1")

# 1. Stampede: 50 requisições simultâneas para uma chave fria
with ThreadPoolExecutor(50) as ex:
    results = list(ex.map(lambda _: get_policy("AP-1")[1], range(50)))
print(f"1. Stampede: {results.count('MISS')} MISS, {results.count('HIT')} HIT, "
      f"chamadas à API legada: {CALLS['api']}")

# 2. Latência HIT vs MISS
RS.delete("cache:policy:AP-2")
t = time.perf_counter(); get_policy("AP-2"); miss = (time.perf_counter() - t) * 1000
t = time.perf_counter(); get_policy("AP-2"); hit = (time.perf_counter() - t) * 1000
print(f"2. Latência: MISS {miss:.0f} ms | HIT {hit:.2f} ms | {miss / hit:.0f}x mais rápido")

# 3. TTL com jitter
ttls = []
for i in range(20):
    RS.delete(f"cache:policy:J{i}")
    get_policy(f"J{i}")
    ttls.append(RS.ttl(f"cache:policy:J{i}"))
print(f"3. TTLs (base 300 s + jitter): min {min(ttls)} s, max {max(ttls)} s")

# 4. Rate limit: 25 mensagens seguidas do mesmo cliente
ok = sum(allow_request("C-TESTE") for _ in range(25))
print(f"4. Rate limit: {ok} de 25 aceitas (limite 20/min)")