from common import R, pg, os_client

try:
    R.execute_command("FT.DROPINDEX", "idx:bench")
except Exception as e:
    print("valkey índice:", e)
n = 0
for key in R.scan_iter(match="bench:*", count=1000):
    R.unlink(key); n += 1
print(f"valkey: {n} chaves removidas")

pg().execute("DROP TABLE IF EXISTS bench")
print("pgvector: tabela bench removida")

if os_client().indices.exists(index="bench"):
    os_client().indices.delete(index="bench")
print("opensearch: índice bench removido")