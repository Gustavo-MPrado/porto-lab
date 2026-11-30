import numpy as np, pandas as pd, uuid
from datetime import datetime, timedelta
from faker import Faker

fake, rng = Faker("pt_BR"), np.random.default_rng(42)
N_CUSTOMERS, DAYS, SESSIONS_PER_DAY = 5_000, 7, 3_000
CHANNELS = {"whatsapp": .55, "app": .20, "voz": .15, "webchat": .10}
INTENTS = {
    "sinistro_auto": ["Bati o carro hoje, placa {placa}, como abro o sinistro?",
                      "Preciso de guincho, estou na {rua}", "Prefiro oficina perto de casa"],
    "segunda_via": ["Quero a segunda via do boleto, meu CPF é {cpf}",
                    "O boleto venceu ontem, ainda posso pagar?", "Prefiro receber por e-mail"],
    "assistencia": ["Estourou um cano aqui em casa", "Preciso de chaveiro urgente",
                    "Só consigo atender depois das 18h"],
    "cotacao": ["Quero cotar seguro para meu carro novo", "Tenho dois filhos que dirigem"],
    "status_sinistro": ["Qual o status do meu sinistro?", "Já liberaram o conserto?"],
}
BOT = ["Entendi. Vou verificar isso para você agora mesmo.",
       "Certo! Para seguir, preciso confirmar alguns dados da sua apólice.",
       "Pronto, registrei sua solicitação. O protocolo foi enviado por mensagem."]
HOURLY = np.array([1,1,1,1,1,2,4,7,9,10,10,9,8,9,9,8,7,7,6,5,4,3,2,1], float)
HOURLY /= HOURLY.sum()

# Distribuição de clientes: Zipf LIMITADO por ranking.
# Cada cliente recebe um peso pela posição num ranking aleatório (1º, 2º, ..., 5.000º).
# O mais ativo fica com ~11% do volume e a maioria vem poucas vezes.
# (A versão anterior, rng.zipf(1.6, N), tinha cauda sem limite: um cliente chegou a 83% do volume.)
customers = [f"C{i:06d}" for i in range(N_CUSTOMERS)]
ranks = rng.permutation(np.arange(1, N_CUSTOMERS + 1))
weights = 1.0 / ranks ** 1.1
weights /= weights.sum()

sessions, turns = [], []
start = datetime(2026, 11, 2)
for d in range(DAYS):
    for _ in range(rng.poisson(SESSIONS_PER_DAY)):
        sid, cid = str(uuid.uuid4()), str(rng.choice(customers, p=weights))
        ch = str(rng.choice(list(CHANNELS), p=list(CHANNELS.values())))
        intent = str(rng.choice(list(INTENTS)))
        ts = start + timedelta(days=d, hours=int(rng.choice(24, p=HOURLY)),
                               seconds=int(rng.integers(0, 3600)))
        n_turns = int(np.clip(round(rng.lognormal(np.log(8), 0.5)), 2, 60))
        sessions.append(dict(session_id=sid, customer_id=cid, channel=ch,
                             intent=intent, started_at=ts, turns=n_turns))
        for t in range(n_turns):
            user = t % 2 == 0
            text = (rng.choice(INTENTS[intent]) if user else rng.choice(BOT)).format(
                placa=fake.license_plate(), cpf=fake.cpf(), rua=fake.street_name())
            ts += timedelta(seconds=float(rng.exponential(25 if user else 3)))
            turns.append(dict(session_id=sid, customer_id=cid, turn=t,
                              role="user" if user else "assistant", text=str(text), ts=ts))

s_df, t_df = pd.DataFrame(sessions), pd.DataFrame(turns)
s_df.to_parquet("data/sessions.parquet")
t_df.to_parquet("data/turns.parquet")
print(len(sessions), "sessões,", len(turns), "turnos")

# Validação da distribuição: o que faltou na primeira versão
por_cliente = s_df.customer_id.value_counts()
print(f"Clientes distintos: {len(por_cliente)} de {N_CUSTOMERS}")
print(f"Maior cliente: {por_cliente.iloc[0]} sessões ({100 * por_cliente.iloc[0] / len(s_df):.1f}% do volume)")
print(f"Top 10 clientes: {100 * por_cliente.head(10).sum() / len(s_df):.1f}% do volume")
print(f"Clientes com 1 sessão: {100 * (por_cliente == 1).mean():.1f}%")