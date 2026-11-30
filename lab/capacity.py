"""Modelo de capacidade. Escala HIPOTÉTICA (substitua pelos dados reais);
parâmetros de forma e custo MEDIDOS no lab."""

BASE = dict(
    sessoes_dia=500_000,        # hipotético
    fator_pico=1.9,             # medido (Passo 6)
    duracao_s=267, ttl_s=1800,  # medido (p95) e decisão de negócio
    turnos=18,                  # medido (p95)
    bytes_turno=600,            # hipotético: respostas reais de LLM (o sintético tem ~74)
    stm_fixo=8_000, stm_k=1.3,  # medido (Passo 8: custo fixo + variável)
    replicas=1, folga=0.25,
    clientes_ativos=8_000_000,  # hipotético
    mem_por_cliente=15,         # hipotético; o lab gerou 1,9 por sessão (Passo 12)
    dim=512, hnsw_m=16,
    tokens_in=530, tokens_out=125,   # medido (Passo 12, prompt v2)
    preco_in=1.0, preco_out=5.0,     # Claude Haiku 4.5, US$ por milhão de tokens
    frac_extracao=1.0,               # fração das sessões que passam pela extração
)

def calc(p):
    lam = p["sessoes_dia"] * p["fator_pico"] / 86_400
    L = lam * (p["duracao_s"] + p["ttl_s"])
    b_sess = p["stm_fixo"] + p["stm_k"] * p["turnos"] * p["bytes_turno"]
    ram_stm = L * b_sess * (1 + p["replicas"]) / (1 - p["folga"])
    n_vet = p["clientes_ativos"] * p["mem_por_cliente"]
    ram_hnsw = 1.1 * (4 * p["dim"] + 8 * p["hnsw_m"]) * n_vet * (1 + p["replicas"])
    llm_mes = p["sessoes_dia"] * 30 * p["frac_extracao"] * (
        p["tokens_in"] * p["preco_in"] + p["tokens_out"] * p["preco_out"]) / 1e6
    return L, ram_stm / 1e9, n_vet / 1e6, ram_hnsw / 1e9, llm_mes

CENARIOS = {
    "base": {},
    "crescimento (+50%)": {"sessoes_dia": 750_000, "clientes_ativos": 12_000_000},
    "estresse (pico 3,5x)": {"fator_pico": 3.5},
    "otimizado": {"ttl_s": 600, "dim": 256, "frac_extracao": 0.3},
}

print(f"{'cenário':22s} {'sessões simult.':>15s} {'RAM STM (GB)':>13s} "
      f"{'vetores (mi)':>13s} {'RAM HNSW (GB)':>14s} {'LLM extração (US$/mês)':>23s}")
for nome, delta in CENARIOS.items():
    L, stm, nv, hnsw, llm = calc({**BASE, **delta})
    print(f"{nome:22s} {L:15,.0f} {stm:13.2f} {nv:13.0f} {hnsw:14.0f} {llm:23,.0f}")