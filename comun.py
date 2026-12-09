"""
comun.py: lo unico que comparten los scripts (como un utils.js).

Entra: nada (se importa).  Sale: nueve funciones, las rutas del almacenamiento y los AJUSTES por defecto.
    cargar_corpus(n)               -> lista de documentos (dicts, como objetos JS)
    cargar_demo2()                 -> lo mismo, con los .md de data/demo2/ (corpus realista, fijo: sin N)
    cargar_subidos()               -> lo mismo, con los .txt/.md de data/subidos/
    preguntar_al_llm(preg, ctx)    -> dict con texto, tokens, ms y coste
    chatear_con_llm(mensajes, mod) -> lo mismo, pero con una conversacion de varios mensajes (la usa RLM)
    chatear_con_herramientas(mensajes, mod, tools) -> lo mismo, pero el modelo puede pedir llamar a funciones (la usa la fase 5, demo 3)
    vectorizar(texto)              -> lista de numeros (el "embedding")
    clave_indice(fuente, n)        -> el nombre corto de un indice dentro de la base unica ("demo24", "demo2", "mios", "ambos24")
    tablas(clave)                  -> los nombres de las tres tablas de ese indice (chunks, vec, fts)
Los ajustes viajan como un dict (como un objeto "options" de JS): cada funcion recibe
aj=AJUSTES y lee de ahi lo que necesita. Sin ajustes, usa los valores por defecto.
Si n > 24 inventa relleno reproducible mezclando frases del corpus real.
Ejemplo (desde la raiz):  python -c "import comun; print(len(comun.cargar_corpus(500)))"
"""
import json
import os
import random
import re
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

# Ajustes por defecto. servidor.py los mezcla con ajustes.json y los pasa a las funciones.
AJUSTES = {
    "top_k": 4,            # cuantos fragmentos recibe el modelo
    "candidatos": 20,      # cuantos resultados pide CADA buscador al hibrido antes de mezclar
    "fragmento": 350,      # caracteres maximos por fragmento
    "solape": 0,           # caracteres que se repiten entre fragmentos vecinos
    "rrf": 60,             # constante de la fusion RRF
    "umbral": 0,           # similitud minima del vector (0 = sin umbral)
    "modelo_llm": LLM_MODELO,
    "modelo_emb": EMB_MODELO,
    "temperatura": 0.2,
    "ventana": 128000,     # tokens maximos de contexto (para el "no cabe")
    "rlm_iteraciones": 8,  # fase 3 (RLM): maximo de vueltas del bucle "codigo -> ejecucion -> salida"
    "rlm_subllamadas": 20, # fase 3: maximo de llamadas a sub-modelo (llm_query) por pregunta
    "rlm_timeout": 5,      # fase 3: segundos maximos por ejecucion de codigo (despues se mata el proceso hijo)
    "rlm_salida": 2000,    # fase 3: caracteres de salida impresa que vuelven al modelo raiz
    "rlm_modelo_raiz": LLM_MODELO,  # fase 3: el modelo que escribe el codigo (por defecto, el del .env)
    "rlm_modelo_sub": LLM_MODELO,   # fase 3: el que contesta las sub-llamadas llm_query
    "mcp_vueltas": 8,      # fase 5 (demo 3): maximo de vueltas "el modelo pide una tool -> se ejecuta -> vuelve el resultado"
    "mcp_timeout": 20,     # fase 5: segundos maximos por llamada al MCP (y para conectar)
    "mcp_salida": 4000,    # fase 5: caracteres maximos del resultado de una tool que vuelven al modelo
    "sistema": ("Responde en espanol, en menos de 60 palabras, usando SOLO el contexto. "
                "Cita el id del documento que uses entre corchetes, por ejemplo [e01]. "
                "Si el contexto no alcanza, di NO ENCONTRADO."),
}

# --- Almacenamiento: UNA sola base SQLite para todos los indices ---
# Cada indice (fuente + N) es un juego de tres tablas con el nombre de su clave como prefijo, dentro de index/ragpro.sqlite.
# Unica excepcion: el grafo HNSW de vectorlite vive en su propio fichero (index/hnsw/<clave>.hnsw): la libreria no lo guarda en SQLite.
DB_RUTA = "index/ragpro.sqlite"
DIR_HNSW = "index/hnsw"


def clave_indice(fuente, n):
    # demo y ambos dependen de N (demo24, demo500, ambos24...); demo2 y mios no
    if fuente in ("demo", "ambos"):
        return "%s%d" % (fuente, n)
    return fuente


def tablas(clave):
    # Los nombres de tabla no se pueden pasar como parametro (?) en SQL, asi que se validan aqui: solo minusculas, digitos y "_"
    if not re.fullmatch(r"[a-z][a-z0-9_]*", clave):
        raise ValueError("clave de indice no valida: " + repr(clave))
    return {"chunks": clave + "_chunks", "vec": clave + "_vec", "fts": clave + "_fts"}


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


def cargar_demo2():
    # Corpus realista: escrito a mano, documentos largos de varios parrafos. Misma lectura que los subidos
    return cargar_subidos("data/demo2", "demo2")


def cargar_subidos(carpeta="data/subidos", tipo="subido"):
    # Cada archivo .txt/.md de la carpeta es un documento: id = nombre sin extension,
    # titulo = primera linea. Las lineas se unen con ". " para que trocear las vea como frases.
    corpus = []
    for archivo in sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []:
        lineas = []
        for linea in open(carpeta + "/" + archivo, encoding="utf-8", errors="replace").read().splitlines():
            if linea.strip() != "":
                lineas.append(linea.strip().rstrip("."))
        if lineas == []:
            continue
        corpus.append({"id": archivo.rsplit(".", 1)[0], "titulo": lineas[0].lstrip("# ")[:80],
                       "tipo": tipo, "texto": ". ".join(lineas) + "."})
    return corpus


def preguntar_al_llm(pregunta, contexto, aj=AJUSTES):
    # El caso de siempre: un mensaje de sistema + "Contexto: ... Pregunta: ..."
    mensajes = [{"role": "system", "content": aj["sistema"]},
                {"role": "user", "content": "Contexto:\n" + contexto + "\n\nPregunta: " + pregunta}]
    return chatear_con_llm(mensajes, aj["modelo_llm"], aj)


def chatear_con_llm(mensajes, modelo, aj=AJUSTES):
    # La conversacion completa (lista de {"role", "content"}): la usa fase3/rlm.py, que habla varias veces
    # con el mismo modelo. Es la UNICA funcion que conoce la API key: nadie mas la toca.
    cuerpo = {"model": modelo, "temperature": aj["temperatura"], "max_tokens": 1500, "messages": mensajes}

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


def chatear_con_herramientas(mensajes, modelo, herramientas, aj=AJUSTES):
    # Como chatear_con_llm, pero el modelo puede pedir llamar a funciones (function-calling nativo, formato OpenAI).
    # Devuelve el mensaje "assistant" entero (con sus tool_calls si los hay) para poder meterlo de vuelta en la conversacion.
    cuerpo = {"model": modelo, "temperature": aj["temperatura"], "max_tokens": 1500, "messages": mensajes}
    if herramientas:
        cuerpo["tools"] = herramientas
    cabeceras = {"Content-Type": "application/json", "User-Agent": "ragpro-demo/2.0",
                 "Authorization": "Bearer " + LLM_KEY, "x-opencode-session": "ragpro-v2"}
    pedido = urllib.request.Request(LLM_URL + "/chat/completions", json.dumps(cuerpo).encode(), cabeceras)
    inicio = time.time()
    respuesta = json.loads(urllib.request.urlopen(pedido, timeout=300).read())
    ms = round((time.time() - inicio) * 1000)
    uso = respuesta["usage"]
    coste = (uso["prompt_tokens"] * PRECIO_ENTRADA + uso["completion_tokens"] * PRECIO_SALIDA) / 1e6
    return {"mensaje": respuesta["choices"][0]["message"], "tokens_entrada": uso["prompt_tokens"],
            "tokens_salida": uso["completion_tokens"], "ms": ms, "coste": coste}


def vectorizar(texto, aj=AJUSTES):
    # Acepta un texto (devuelve un vector) o una lista de textos (devuelve una lista
    # de vectores): vectorizar de 32 en 32 hace una peticion HTTP por lote, no una por texto.
    es_un_texto = isinstance(texto, str)
    cuerpo = {"model": aj["modelo_emb"], "input": [texto] if es_un_texto else texto}
    cabeceras = {"Content-Type": "application/json", "User-Agent": "ragpro-demo/2.0",
                 "Authorization": "Bearer ollama"}  # Ollama local no valida la clave
    pedido = urllib.request.Request(EMB_URL + "/embeddings", json.dumps(cuerpo).encode(), cabeceras)
    respuesta = json.loads(urllib.request.urlopen(pedido, timeout=300).read())
    vectores = [item["embedding"] for item in respuesta["data"]]
    return vectores[0] if es_un_texto else vectores
