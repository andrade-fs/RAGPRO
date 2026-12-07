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

# --- Configuracion: variables de entorno, con el .env como respaldo ---
# (lo que hace dotenv en Node: lee KEY=valor y lo mete en process.env;
# lo que ya este en el entorno real manda sobre el archivo)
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

# Precio en USD por millon de tokens: solo sirve para estimar el coste
PRECIO_ENTRADA = 0.28
PRECIO_SALIDA = 0.42


def cargar_corpus(n=24):
    corpus = json.load(open("data/actividades.json", encoding="utf-8"))  # array de objetos
    if n <= len(corpus):
        return corpus[:n]

    # Para probar la escalabilidad hace falta mas texto del que tenemos, asi que
    # se inventan documentos nuevos pegando 3 frases sueltas de documentos reales.
    # Semilla fija (42): siempre salen los mismos, y el corpus de 500 es el
    # principio del de 5000.
    # Los documentos que usan las preguntas de prueba (clave) no se tocan, y se
    # descartan las frases que hablan de sus temas: si no, el relleno compite
    # con la respuesta correcta y la comparacion deja de ser justa.
    clave = ["r04", "n06", "e09", "r03", "e08", "r01", "r05"]
    prohibido = ["glute", "dolor", "recuper", "kettlebell", "burpee", "serrato", "goblet", "volumen", "descarga"]
    frases = []  # cada elemento: [frase, tipo, titulo del documento de origen]
    for doc in corpus:
        if doc["id"] in clave:
            continue
        for frase in doc["texto"].split(". "):
            es_valida = True
            for palabra in prohibido:
                if palabra in frase.lower():
                    es_valida = False
            if es_valida:
                frases.append([frase.rstrip("."), doc["tipo"], doc["titulo"]])

    azar = random.Random(42)
    for i in range(n - len(corpus)):
        origen = azar.choice(frases)
        elegidas = azar.sample(frases, 3)
        texto = ". ".join([f[0] for f in elegidas]) + "."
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

    # Es un fetch() de JS con la libreria estandar: POST de un JSON y leer el JSON de vuelta.
    # El User-Agent propio es necesario: el gateway bloquea el "Python-urllib" por defecto.
    cabeceras = {"Content-Type": "application/json", "User-Agent": "ragpro-demo/2.0",
                 "Authorization": "Bearer " + LLM_KEY, "x-opencode-session": "ragpro-v2"}
    pedido = urllib.request.Request(LLM_URL + "/chat/completions", json.dumps(cuerpo).encode(), cabeceras)
    inicio = time.time()
    respuesta = json.loads(urllib.request.urlopen(pedido, timeout=300).read())
    ms = round((time.time() - inicio) * 1000)

    uso = respuesta["usage"]  # el proveedor cuenta los tokens: es lo que se cobra
    coste = (uso["prompt_tokens"] * PRECIO_ENTRADA + uso["completion_tokens"] * PRECIO_SALIDA) / 1e6
    return {"texto": respuesta["choices"][0]["message"]["content"] or "",
            "tokens_entrada": uso["prompt_tokens"], "tokens_salida": uso["completion_tokens"],
            "ms": ms, "coste": coste}


def vectorizar(texto):
    # Acepta un texto (devuelve un vector) o una lista de textos (devuelve una lista
    # de vectores): vectorizar de 32 en 32 hace una peticion HTTP por lote, no una por texto.
    es_un_texto = isinstance(texto, str)
    cuerpo = {"model": EMB_MODELO, "input": [texto] if es_un_texto else texto}
    cabeceras = {"Content-Type": "application/json", "User-Agent": "ragpro-demo/2.0",
                 "Authorization": "Bearer ollama"}  # Ollama local no valida la clave
    pedido = urllib.request.Request(EMB_URL + "/embeddings", json.dumps(cuerpo).encode(), cabeceras)
    respuesta = json.loads(urllib.request.urlopen(pedido, timeout=300).read())
    vectores = [item["embedding"] for item in respuesta["data"]]
    return vectores[0] if es_un_texto else vectores
