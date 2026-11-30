from common import RS, RR, embed, llm, DIM

print("valkey primary:", RS.ping(), "| reader:", RR.ping())
v = embed(["Bati o carro hoje, como abro o sinistro?"])
print("embedding:", v.shape, "norma²:", round(float((v ** 2).sum()), 3))
txt, usage = llm("Responda apenas a palavra: ok")
print("llm:", repr(txt), usage)