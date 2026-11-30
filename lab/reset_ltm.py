from common import R, pg, os_client

pg().execute("TRUNCATE memories")
if os_client().indices.exists(index="memories"):
    os_client().indices.delete(index="memories")
try:
    R.execute_command("FT.DROPINDEX", "idx:ltm")
except Exception as e:
    print("valkey:", e)
n = 0
for pattern in ("ltm:*", "idx:*:ltm"):          # SCAN só em lab; em produção, use os índices por cliente
    for key in R.scan_iter(match=pattern, count=500):
        R.unlink(key); n += 1
print(f"stores limpos | {n} chaves removidas do Valkey")