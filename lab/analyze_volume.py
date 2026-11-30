import duckdb

Q = {
    "1. Sessões por hora (média diária)": """
        SELECT hour(started_at) AS h, round(count(*) / 7.0) AS sessoes
        FROM 'data/sessions.parquet' GROUP BY 1 ORDER BY 1""",
    "2. Turnos por sessão (p50, p95, p99)": """
        SELECT quantile_cont(turns, [0.5, 0.95, 0.99]) FROM 'data/sessions.parquet'""",
    "3. Bytes por turno (p50, p95, p99)": """
        SELECT quantile_cont(strlen(text), [0.5, 0.95, 0.99]) FROM 'data/turns.parquet'""",
    "4. Duração da sessão em segundos (p50, p95)": """
        SELECT quantile_cont(dur, [0.5, 0.95]) FROM (
            SELECT epoch(max(ts)) - epoch(min(ts)) AS dur
            FROM 'data/turns.parquet' GROUP BY session_id)""",
    "5. % de clientes recorrentes": """
        SELECT round(100 * avg((n > 1)::INT), 1) FROM (
            SELECT customer_id, count(*) n FROM 'data/sessions.parquet' GROUP BY 1)""",
    "6. Mix por canal (%)": """
        SELECT channel, round(count(*) * 100.0 / sum(count(*)) OVER (), 1)
        FROM 'data/sessions.parquet' GROUP BY 1 ORDER BY 2 DESC""",
}

for title, sql in Q.items():
    print(f"\n{title}")
    for row in duckdb.sql(sql).fetchall():
        print("  ", row)