import time, uuid
from typing import TypedDict
import numpy as np
from langgraph.graph import StateGraph, START, END
from common import llm
from stm import append_turn, get_context
from ltm import maybe_summarize
from retrieve import qv, search_pg
from semantic_cache import setup as sc_setup, lookup, store
from tech_cache import allow_request

FAQ_INTENTS = {"segunda_via", "cotacao"}     # em produção, vem de um classificador
TIMINGS = {}

def timed(name):
    def deco(fn):
        def wrap(s):
            t = time.perf_counter()
            out = fn(s)
            TIMINGS.setdefault(name, []).append((time.perf_counter() - t) * 1000)
            return out
        return wrap
    return deco

class S(TypedDict, total=False):
    cid: str; sid: str; channel: str; intent: str; message: str
    q: object; context: dict; memories: list; answer: str
    cached: bool; cache_sim: float; tokens: dict

@timed("guard")
def guard(s):
    if not allow_request(s["cid"]):
        return {"answer": "Recebi muitas mensagens seguidas. Aguarde um instante, por favor."}
    append_turn(s["cid"], s["sid"], "user", s["message"], s["channel"])
    return {}

@timed("embed")
def embed_q(s):
    return {"q": qv(s["message"])}

@timed("try_cache")
def try_cache(s):
    if s["intent"] not in FAQ_INTENTS:
        return {"cache_sim": 0.0}
    hit, sim = lookup(s["q"], s["intent"])
    return {"answer": hit, "cached": True, "cache_sim": sim} if hit else {"cache_sim": sim}

@timed("load_memory")
def load_memory(s):
    return {"context": get_context(s["cid"], s["sid"]),
            "memories": search_pg(s["cid"], s["q"], s["message"])}

@timed("respond")
def respond(s):
    mem = "\n".join(f"- {m}" for m, _ in s["memories"]) or "(nenhuma)"
    ctx = s["context"]
    prompt = ("Você é o assistente de atendimento de uma seguradora. Seja breve e cordial, em até 3 frases.\n"
              "Memórias do cliente (podem estar desatualizadas; confirme antes de agir):\n"
              f"{mem}\nResumo da conversa: {ctx['summary'] or '(início)'}\n"
              "Últimos turnos:\n" + "\n".join(ctx["turns"]) +
              "\nResponda à última mensagem do cliente.")
    ans, usage = llm(prompt, max_tokens=300, temperature=0.2)
    first_turn_faq = s["intent"] in FAQ_INTENTS and len(ctx["turns"]) <= 1 and not s["memories"]
    if first_turn_faq:                      # só cacheia resposta sem personalização
        store(s["message"], s["intent"], ans, s["q"])
    return {"answer": ans, "tokens": usage}

@timed("persist")
def persist(s):
    append_turn(s["cid"], s["sid"], "assistant", s["answer"], s["channel"])
    maybe_summarize(s["cid"], s["sid"])
    return {}

g = StateGraph(S)
for name, fn in [("guard", guard), ("embed", embed_q), ("try_cache", try_cache),
                 ("load_memory", load_memory), ("respond", respond), ("persist", persist)]:
    g.add_node(name, fn)
g.add_edge(START, "guard")
g.add_conditional_edges("guard", lambda s: "end" if s.get("answer") else "go",
                        {"end": END, "go": "embed"})
g.add_edge("embed", "try_cache")
g.add_conditional_edges("try_cache", lambda s: "hit" if s.get("answer") else "miss",
                        {"hit": "persist", "miss": "load_memory"})
g.add_edge("load_memory", "respond")
g.add_edge("respond", "persist")
g.add_edge("persist", END)
agent = g.compile()

def ask(cid, sid, channel, intent, message):
    out = agent.invoke({"cid": cid, "sid": sid, "channel": channel, "intent": intent, "message": message})
    tag = "CACHE" if out.get("cached") else "LLM"
    print(f"[{channel:8s}|{tag:5s}|sim={out.get('cache_sim', 0):.3f}] {message}\n   → {out['answer']}\n")

if __name__ == "__main__":
    sc_setup()

    print("=== Cenário 1: semantic cache (clientes novos, pergunta de FAQ) ===")
    ask("C-NOVO-1", str(uuid.uuid4()), "whatsapp", "segunda_via", "Quero a segunda via do boleto")
    ask("C-NOVO-2", str(uuid.uuid4()), "app", "segunda_via", "Quero a segunda via do boleto")
    ask("C-NOVO-3", str(uuid.uuid4()), "webchat", "segunda_via", "Preciso da segunda via do meu boleto")

    print("=== Cenário 2: omnicanal com memória de longo prazo (cliente recorrente) ===")
    cid, sid = "C000868", str(uuid.uuid4())
    ask(cid, sid, "whatsapp", "sinistro_auto", "Bati o carro agora, como abro o sinistro?")
    ask(cid, sid, "voz", "status_sinistro", "Oi, falei com vocês no WhatsApp agora há pouco sobre a batida. E aí?")

    print("=== Latência por nó (ms) ===")
    for name, v in TIMINGS.items():
        print(f"  {name:12s} p50 {np.percentile(v, 50):7.1f} | máx {max(v):7.1f} | n={len(v)}")