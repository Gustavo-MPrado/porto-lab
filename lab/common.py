import os, json
import boto3, numpy as np, redis

REGION = os.environ.get("AWS_REGION", "us-east-2")
DIM = 512                                             # Titan v2 aceita 256, 512 ou 1024
EMBED_MODEL = "amazon.titan-embed-text-v2:0"
LLM_MODEL = os.environ.get("LLM_MODEL", "us.amazon.nova-lite-v1:0")   # troque para o Claude quando liberar

bedrock = boto3.client("bedrock-runtime", region_name=REGION)

def _valkey(host, decode):
    return redis.Redis(host=host, port=6379, ssl=True,
                       password=os.environ["VALKEY_PASSWORD"],
                       decode_responses=decode,
                       socket_timeout=2, socket_connect_timeout=2,
                       retry_on_timeout=True)

R  = _valkey(os.environ["VALKEY_HOST"], False)     # bytes (vetores)
RS = _valkey(os.environ["VALKEY_HOST"], True)      # strings
RR = _valkey(os.environ["VALKEY_READER"], True)    # leituras na réplica

def embed(texts, kind=None):
    """Titan v2 normalizado: produto interno = cosseno. 'kind' mantido por compatibilidade."""
    out = []
    for t in texts:
        resp = bedrock.invoke_model(modelId=EMBED_MODEL, body=json.dumps(
            {"inputText": t, "dimensions": DIM, "normalize": True}))
        out.append(json.loads(resp["body"].read())["embedding"])
    return np.asarray(out, dtype=np.float32)

def llm(prompt, max_tokens=512, temperature=0.0):
    r = bedrock.converse(modelId=LLM_MODEL,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": temperature})
    return r["output"]["message"]["content"][0]["text"], r["usage"]

import psycopg
from pgvector.psycopg import register_vector
from opensearchpy import OpenSearch

_pg = None
def pg():
    """Conexão persistente reutilizada (em produção: pool de conexões ou RDS Proxy)."""
    global _pg
    if _pg is None or _pg.closed:
        _pg = psycopg.connect(host=os.environ["PG_HOST"], dbname="lab", user="lab",
                              password=os.environ["PG_PASSWORD"], sslmode="require",
                              autocommit=True)
        register_vector(_pg)
    return _pg

_os = None
def os_client():
    global _os
    if _os is None:
        _os = OpenSearch(hosts=[{"host": os.environ["OS_HOST"], "port": 443}],
                         http_auth=("lab", os.environ["OS_PASSWORD"]),
                         use_ssl=True, verify_certs=True, timeout=30)
    return _os