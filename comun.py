"""
comun.py: lo unico que comparten los scripts (como un utils.js).

Entra: nada (se importa).  Sale: tres funciones.
    cargar_corpus(n)               -> lista de documentos (dicts, como objetos JS)
    preguntar_al_llm(preg, ctx)    -> dict con texto, tokens, ms y coste
    vectorizar(texto)              -> lista de numeros (el "embedding")
Si n > 24 inventa relleno reproducible mezclando frases del corpus real.
Ejemplo (desde la raiz):  python -c "import comun; print(len(comun.cargar_corpus(500)))"
"""
import json
import os
import random
import time
import urllib.request

# --- .env a mano (como dotenv): KEY=valor por linea; el entorno real manda ---
if os.path.exists(".env"):
    for linea in open(".env", encoding="utf-8"):
        if "=" in linea and not linea.startswith("#"):
            clave, valor = linea.strip().split("=", 1)
            os.environ.setdefault(clave, valor)

LLM_URL = os.environ.get("RAGPRO_BASE_URL", "https://opencode.ai/zen/go/v1")
LLM_KEY = os.environ.get("OPENCODE_GO_API_KEY", "")
LLM_MODELO = os.environ.get("RAGPRO_MODEL", "deepseek-v4.1-flash")
EMB_URL = os.environ.get("RAGPRO_EMBED_BASE_URL", "http://127.0.0.1:11434/v1")
EMB_MODELO = os.environ.get("RAGPRO_EMBED_MODEL", "bge-m3")

# USD por millon de tokens (entrada, salida): para estimar el coste
PRECIO_ENTRADA = 0.28
PRECIO_SALIDA = 0.42


def post_json(url, cuerpo):
    # fetch() de JS, pero con la libreria estandar. El User-Agent propio
    # evita que el WAF del gateway bloquee el "Python-urllib" por defecto.
    cabeceras = {"Content-Type": "application/json", "User-Agent": "ragpro-demo/2.0",
                 "Authorization": "Bearer " + (LLM_KEY or "ollama"),
                 "x-opencode-session": "ragpro-v2"}
    pedido = urllib.request.Request(url, json.dumps(cuerpo).encode(), cabeceras)
    return json.loads(urllib.request.urlopen(pedido, timeout=300).read())


def cargar_corpus(n=24):
    corpus = json.load(open("data/actividades.json", encoding="utf-8"))
    if n <= len(corpus):
        return corpus[:n]
    # Relleno: documentos nuevos armados con frases de los documentos NO clave.
    # Semilla fija -> siempre salen los mismos; el de N=500 es prefijo del de 5000.
    # Los documentos de las preguntas de prueba se quedan intactos, y se descartan
    # las frases que tocan sus temas (si no, el relleno compite con la respuesta).
    clave = ["r04", "n06", "e09", "r03", "e08", "r01", "r05"]
    prohibido = ["glute", "dolor", "recuper", "kettlebell", "burpee", "serrato", "goblet", "volumen", "descarga"]
    frases = []  # lista de [frase, tipo, titulo del documento de origen]
    for doc in corpus:
        if doc["id"] in clave:
            continue
        for frase in doc["texto"].split(". "):
            if not any(p in frase.lower() for p in prohibido):
                frases.append([frase.rstrip("."), doc["tipo"], doc["titulo"]])
    azar = random.Random(42)
    for i in range(n - len(corpus)):
        origen = azar.choice(frases)
        texto = ". ".join([f[0] for f in azar.sample(frases, 3)]) + "."
        corpus.append({"id": "x%04d" % i, "titulo": "Nota %d sobre %s" % (i, origen[2].lower()),
                       "tipo": origen[1], "texto": texto})
    return corpus


def preguntar_al_llm(pregunta, contexto):
    sistema = ("Responde en espanol, en menos de 60 palabras, usando SOLO el contexto. "
               "Cita el id del documento que uses entre corchetes, por ejemplo [e01]. "
               "Si el contexto no alcanza, di NO ENCONTRADO.")
    cuerpo = {"model": LLM_MODELO, "temperature": 0.2, "max_tokens": 1500,
              "messages": [{"role": "system", "content": sistema},
                           {"role": "user", "content": "Contexto:\n" + contexto + "\n\nPregunta: " + pregunta}]}
    t0 = time.time()
    r = post_json(LLM_URL + "/chat/completions", cuerpo)
    uso = r["usage"]
    coste = (uso["prompt_tokens"] * PRECIO_ENTRADA + uso["completion_tokens"] * PRECIO_SALIDA) / 1e6
    return {"texto": r["choices"][0]["message"]["content"] or "",
            "tokens_entrada": uso["prompt_tokens"], "tokens_salida": uso["completion_tokens"],
            "ms": round((time.time() - t0) * 1000), "coste": coste}


def vectorizar(texto):
    # Acepta un texto (devuelve un vector) o una lista (devuelve lista de vectores).
    una_sola = isinstance(texto, str)
    r = post_json(EMB_URL + "/embeddings", {"model": EMB_MODELO, "input": [texto] if una_sola else texto})
    vectores = [item["embedding"] for item in r["data"]]
    return vectores[0] if una_sola else vectores
