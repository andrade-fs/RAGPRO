"""
rlm.py: Recursive Language Model (RLM). El texto largo NO va en el prompt: vive como VARIABLE en un REPL.

Entra: una pregunta, el corpus completo (lista de documentos) y los ajustes (topes y modelos de RLM).
Sale: la respuesta + metricas (iteraciones, sub-llamadas, tokens TOTALES, ms, coste) + la TRAZA completa
      (por iteracion: codigo que escribio el modelo, salida truncada y sub-llamadas con su pregunta y respuesta).
Problema que resuelve respecto a la fase 1 y 2:
  - 1A mete todo el corpus en el prompt: crece con el corpus y acaba por no caber.
  - Fase 2 busca con un indice que tu construiste y eliges tu (trocear, vectores, BM25...).
  - RLM deja que EL MODELO decida como explorar: ve solo metadatos ("contexto: 1.4M caracteres, 5000
    documentos"), escribe codigo Python (len, slicing, regex, split por documentos) y lo ejecuta en un REPL;
    solo le vuelve lo que imprime, truncado. Con llm_query(texto) puede pedir a un sub-modelo que lea un trozo.
    Itera hasta llamar a final(respuesta). Idea del paper "Recursive Language Models" (Zhang, Kraska, Khattab,
    MIT CSAIL, arXiv 2512.24601). Este archivo es una version minima hecha a mano, sin el paquete `rlms`.
  - Honestidad: un trabajo posterior (arXiv 2603.02615) reporta que cuando el contexto YA CABE en la ventana,
    RLM puede salir peor (y mas lento y caro) que meterlo todo. Mira docs/12-rlm.md.

SEGURIDAD (leer): el codigo lo escribe el modelo, asi que es NO CONFIABLE. Se ejecuta en un PROCESO HIJO aparte
(un `node child_process.fork` que no hereda nada) con: builtins restringidos (sin open, import, eval, exec...),
entorno VACIO (no ve la API key ni el .env), carpeta de trabajo temporal, timeout duro con kill, y llm_query hecho
como mensaje al padre por un pipe: el padre es quien habla con el LLM; el hijo nunca tiene credenciales ni red.
NO es un sandbox completo (ver "limites" en docs/12-rlm.md): vale para uso local en 127.0.0.1, no para
exponerlo a desconocidos.
Ejemplo (desde la raiz):  python -m fase3.rlm "que ejercicio trabaja el serrato?"
"""
import json
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import comun

# ---------------------------------------------------------------------------------------------
# 1) EL PROGRAMA DEL HIJO. Es un programa de Python guardado como texto: el padre lo lanza con `python -c`.
#    Habla con el padre por lineas JSON (stdin = ordenes, stdout = respuestas). Su estado (las variables que
#    define el codigo del modelo) se queda vivo entre ordenes: es el "REPL persistente".
# ---------------------------------------------------------------------------------------------
CODIGO_HIJO = r'''
import ast, builtins, json, os, re, sys, types

entrada, salida = sys.stdin, sys.stdout   # el canal con el padre; el codigo del modelo NO tiene acceso a el
TOPE_IMPRESO = 100000                     # aunque el padre trunque despues, aqui tampoco se acumula sin limite

try:  # mejor esfuerzo: limitar la memoria (en macOS no siempre se puede; el timeout con kill es la defensa real)
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
except Exception:
    pass

def enviar(mensaje):
    salida.write(json.dumps(mensaje) + "\n")
    salida.flush()

impreso = []
def mi_print(*cosas):                     # el print del modelo escribe en una lista, no en el canal del padre
    if sum(len(x) for x in impreso) < TOPE_IMPRESO:
        impreso.append(" ".join(str(c) for c in cosas) + "\n")

estado = {"final": None}
def final(respuesta):                     # el modelo llama a final("...") para terminar
    estado["final"] = str(respuesta)

def llm_query(texto):                     # NO habla con el LLM: le pide al PADRE que lo haga, por el pipe
    enviar({"tipo": "llm_query", "texto": str(texto)})
    return json.loads(entrada.readline())["respuesta"]

# Solo estas funciones existen para el codigo del modelo: sin open, import, eval, exec, getattr, type, etc.
PERMITIDOS = ["abs", "all", "any", "bool", "chr", "dict", "divmod", "enumerate", "filter", "float", "int", "isinstance",
              "len", "list", "map", "max", "min", "ord", "range", "repr", "reversed", "round", "set", "slice", "sorted",
              "str", "sum", "tuple", "zip", "Exception", "ValueError", "KeyError", "IndexError", "TypeError"]
SEGUROS = {nombre: getattr(builtins, nombre) for nombre in PERMITIDOS}
SEGUROS["print"] = mi_print

# `re` entero daria acceso a otros modulos (re.enum.sys...): se entrega solo un objeto con las funciones utiles
mi_re = types.SimpleNamespace(findall=re.findall, finditer=re.finditer, search=re.search, match=re.match,
                              fullmatch=re.fullmatch, sub=re.sub, split=re.split, compile=re.compile, escape=re.escape,
                              IGNORECASE=re.IGNORECASE, MULTILINE=re.MULTILINE, DOTALL=re.DOTALL, I=re.I, M=re.M, S=re.S)

espacio = {"__builtins__": SEGUROS, "re": mi_re, "llm_query": llm_query, "final": final}

def revisar(codigo):
    # Revision ANTES de ejecutar: sin imports y sin nada con "__" (asi no se llega a __class__, __globals__, etc.)
    for nodo in ast.walk(ast.parse(codigo)):
        if isinstance(nodo, (ast.Import, ast.ImportFrom)):
            raise PermissionError("import no permitido (ya tienes re, llm_query y final)")
        if isinstance(nodo, ast.Attribute) and "__" in nodo.attr:
            raise PermissionError("atributos con __ no permitidos")
        if isinstance(nodo, ast.Name) and "__" in nodo.id:
            raise PermissionError("nombres con __ no permitidos")
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and "__" in nodo.value:
            raise PermissionError("textos con __ no permitidos")

while True:
    linea = entrada.readline()
    if not linea:
        break                             # el padre cerro el pipe: terminar
    orden = json.loads(linea)
    if orden["tipo"] == "init":
        espacio["contexto"] = orden["contexto"]
        # entorno: los NOMBRES de variables de entorno que ve este proceso (para comprobar que esta vacio)
        enviar({"tipo": "listo", "entorno": sorted(os.environ), "cwd": os.getcwd()})
    elif orden["tipo"] == "ejecutar":
        del impreso[:]
        estado["final"] = None
        error = ""
        try:
            revisar(orden["codigo"])
            exec(compile(orden["codigo"], "<repl>", "exec"), espacio)
        except BaseException as fallo:
            error = type(fallo).__name__ + ": " + str(fallo)
        enviar({"tipo": "fin", "salida": "".join(impreso)[:TOPE_IMPRESO], "error": error, "final": estado["final"]})
'''

PROMPT_SUB = "Responde en espanol, de forma breve y literal, usando SOLO el texto que te doy. Si no esta, di NO ENCONTRADO."


# ---------------------------------------------------------------------------------------------
# 2) EL PADRE: arrancar, hablar con y matar al hijo (sin clases: un hijo es un dict con sus piezas)
# ---------------------------------------------------------------------------------------------
def enviar(hijo, mensaje):
    hijo["proceso"].stdin.write(json.dumps(mensaje) + "\n")  # json.dumps escapa todo a ASCII: el pipe no se rompe
    hijo["proceso"].stdin.flush()


def iniciar_hijo(contexto):
    carpeta = tempfile.mkdtemp(prefix="rlm_")  # directorio de trabajo temporal: aunque escribiera, solo veria esto
    proceso = subprocess.Popen(
        [sys.executable, "-I", "-c", CODIGO_HIJO],  # -I = modo aislado: ignora PYTHON* y el site del usuario
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
        cwd=carpeta,
        env={})  # ENTORNO VACIO: el hijo no hereda la API key, ni el .env, ni el PATH, ni nada
    cola = queue.Queue()  # un hilo lee las lineas del hijo y las deja en una cola (asi podemos esperar con timeout)

    def leer():
        for linea in proceso.stdout:
            cola.put(linea)
        cola.put(None)  # None = el hijo termino (murio o cerro stdout)
    threading.Thread(target=leer, daemon=True).start()
    hijo = {"proceso": proceso, "cola": cola, "carpeta": carpeta}
    enviar(hijo, {"tipo": "init", "contexto": contexto})
    hijo["listo"] = json.loads(hijo["cola"].get(timeout=30))  # {"tipo": "listo", "entorno": [...], "cwd": ...}
    return hijo


def cerrar_hijo(hijo):
    hijo["proceso"].kill()
    hijo["proceso"].wait()
    shutil.rmtree(hijo["carpeta"], ignore_errors=True)


def ejecutar(hijo, codigo, timeout, atender_llm):
    # Manda el codigo al hijo y espera su "fin". Mientras tanto atiende sus llm_query. Si pasa el timeout, KILL.
    enviar(hijo, {"tipo": "ejecutar", "codigo": codigo})
    limite = time.time() + timeout
    while True:
        try:
            linea = hijo["cola"].get(timeout=max(0.01, limite - time.time()))
        except queue.Empty:  # se acabo el tiempo (p. ej. un `while True: pass`): se mata el proceso entero
            cerrar_hijo(hijo)
            return {"salida": "", "error": "TimeoutError: pasaron %s s; se mato el proceso y se perdieron tus variables" % timeout,
                    "final": None, "reiniciar": True}
        if linea is None:
            cerrar_hijo(hijo)
            return {"salida": "", "error": "el proceso del REPL termino de golpe (¿memoria?)", "final": None, "reiniciar": True}
        mensaje = json.loads(linea)
        if mensaje["tipo"] == "llm_query":
            antes = time.time()
            respuesta = atender_llm(mensaje["texto"])  # el PADRE habla con el LLM; el hijo solo recibe el texto
            enviar(hijo, {"respuesta": respuesta})
            limite += time.time() - antes  # el tiempo que tarda el LLM no cuenta para el timeout del codigo
        else:
            return mensaje  # tipo "fin": {"salida", "error", "final"}


# ---------------------------------------------------------------------------------------------
# 3) PIEZAS DEL BUCLE
# ---------------------------------------------------------------------------------------------
def corta(texto, n):
    return texto if len(texto) <= n else texto[:n] + "... [+%d caracteres]" % (len(texto) - n)


def armar_contexto(corpus):
    # El mismo formato que 1A ("[id] titulo: texto" por linea), pero esto NO va al prompt: va a la variable `contexto`
    contexto = ""
    for doc in corpus:
        contexto += "[" + doc["id"] + "] " + doc["titulo"] + ": " + doc["texto"] + "\n"
    return contexto


def prompt_raiz(caracteres, n_docs, aj):
    return ("Eres un agente que responde preguntas sobre un texto largo SIN verlo. El texto esta en la variable `contexto` "
            "de un REPL de Python (%d caracteres, %d documentos; cada documento es una linea con el formato "
            "\"[id] titulo: texto\").\n\n"
            "Escribe codigo Python en bloques ```repl ... ```. Se ejecuta y solo te vuelve lo que imprimas con print(), "
            "TRUNCADO a %d caracteres: imprime poco. El estado se conserva entre bloques.\n"
            "Tienes: contexto (str), re (findall, search, finditer, split, sub, compile), "
            "llm_query(texto) -> str (pregunta a un sub-modelo sobre un trozo que le pases; maximo %d llamadas en total), "
            "y final(respuesta) para terminar. No hay open ni import.\n\n"
            "Estrategia: mira el principio con contexto[:300], busca palabras clave con re, lee solo los documentos "
            "relevantes, y usa llm_query solo si necesitas que un modelo lea un trozo largo. "
            "IMPORTANTE: no llames a final() en el mismo bloque en que exploras: primero mira la salida y SOLO en un bloque posterior, "
            "cuando ya hayas leido los documentos relevantes, llama a final(). "
            "Cuando sepas la respuesta llama a final(\"...\"): en espanol, menos de 60 palabras, citando los ids de "
            "los documentos que uses entre corchetes, por ejemplo [e01]. Si no hay informacion, final(\"NO ENCONTRADO\")."
            % (caracteres, n_docs, aj["rlm_salida"], aj["rlm_subllamadas"]))


def bloques_repl(texto):
    # Saca el codigo de los bloques ```repl ... ``` (se acepta tambien ```python, que los modelos usan por costumbre)
    return [b.strip("\n") for b in re.findall(r"```(?:repl|python)[ \t]*\n(.*?)```", texto, re.DOTALL)]


def sin_codigo(texto):
    return re.sub(r"```.*?```", "", texto, flags=re.DOTALL).strip()


# ---------------------------------------------------------------------------------------------
# 4) EL BUCLE. `llm` es la funcion que habla con el LLM (por defecto la real); se puede pasar otra, como un mock en JS
# ---------------------------------------------------------------------------------------------
def responder(pregunta, corpus, aj=comun.AJUSTES, llm=comun.chatear_con_llm):
    inicio = time.time()
    contexto = armar_contexto(corpus)
    max_iteraciones, max_subs = max(1, aj["rlm_iteraciones"]), max(0, aj["rlm_subllamadas"])
    timeout = max(1, aj["rlm_timeout"])
    totales = {"tokens_entrada": 0, "tokens_salida": 0, "coste": 0, "subllamadas": 0}
    topes = []       # que topes se agotaron: "iteraciones", "subllamadas"
    traza = []       # un dict por iteracion: lo que ve la pantalla
    actual = {"subllamadas": []}  # las sub-llamadas de la iteracion en curso (las llena atender_llm)

    def llamar(mensajes, modelo):  # una llamada al LLM, sumando sus tokens y coste a los totales
        r = llm(mensajes, modelo, aj)
        totales["tokens_entrada"] += r["tokens_entrada"]
        totales["tokens_salida"] += r["tokens_salida"]
        totales["coste"] += r["coste"]
        return r

    def atender_llm(texto):  # lo que pasa cuando el codigo del modelo llama a llm_query(texto)
        if totales["subllamadas"] >= max_subs:
            if "subllamadas" not in topes:
                topes.append("subllamadas")
            return "ERROR: tope de sub-llamadas alcanzado (%d). Responde con final() usando lo que ya sabes." % max_subs
        totales["subllamadas"] += 1
        try:
            r = llamar([{"role": "system", "content": PROMPT_SUB}, {"role": "user", "content": texto[:comun.AJUSTES["ventana"] * 3]}],
                       aj["rlm_modelo_sub"])
            respuesta = r["texto"]
        except Exception as error:  # un fallo de red en una sub-llamada no tumba el bucle: el codigo ve el error
            respuesta = "ERROR en la sub-llamada: " + str(error)
        actual["subllamadas"].append({"pregunta": corta(texto, 400), "respuesta": corta(respuesta, 400)})
        return respuesta

    prompt = prompt_raiz(len(contexto), len(corpus), aj)
    mensajes = [{"role": "system", "content": prompt},
                {"role": "user", "content": "Pregunta: " + pregunta + "\n\nEmpieza explorando la variable contexto."}]
    hijo = iniciar_hijo(contexto)
    entorno_hijo = hijo["listo"]["entorno"]
    final = None
    forzada = False
    sin_bloque = 0   # respuestas seguidas sin ningun bloque ```repl
    try:
        for n in range(1, max_iteraciones + 1):
            r = llamar(mensajes, aj["rlm_modelo_raiz"])
            codigos = bloques_repl(r["texto"])
            paso = {"n": n, "prosa": corta(sin_codigo(r["texto"]), 600), "codigo": "\n\n".join(codigos), "salida": "",
                    "error": "", "subllamadas": [], "tokens_entrada": r["tokens_entrada"], "tokens_salida": r["tokens_salida"]}
            traza.append(paso)
            if codigos == []:
                # Sin bloque ```repl: a veces el modelo se equivoca de formato (o responde en texto). Se le avisa UNA vez;
                # si repite, su texto se toma como respuesta final.
                sin_bloque += 1
                if sin_bloque >= 2:
                    final = r["texto"].strip()
                    paso["salida"] = "(otra vez sin codigo: su texto se toma como respuesta final)"
                    break
                paso["salida"] = "(sin bloque ```repl: se le pidio que escribiera codigo)"
                mensajes.append({"role": "assistant", "content": r["texto"]})
                mensajes.append({"role": "user", "content": "No encontre ningun bloque ```repl en tu respuesta. Escribe tu codigo dentro de un "
                                 "bloque ```repl ... ``` (o llama a final(...) dentro de uno)."})
                continue
            sin_bloque = 0
            actual["subllamadas"] = paso["subllamadas"]
            salidas = []
            for codigo in codigos:
                res = ejecutar(hijo, codigo, timeout, atender_llm)
                salidas.append(res["salida"] + ("ERROR: " + res["error"] + "\n" if res["error"] else ""))
                if res["error"]:
                    paso["error"] = res["error"]
                if res.get("reiniciar"):  # el hijo murio (timeout...): uno nuevo, con el contexto pero sin variables
                    hijo = iniciar_hijo(contexto)
                if res["final"] is not None and res["final"].strip() != "":  # un final("") vacio no cuenta
                    final = res["final"]
                    break
            vista = corta("".join(salidas), aj["rlm_salida"])  # lo UNICO que vuelve al modelo raiz
            paso["salida"] = vista
            if final is not None:
                break
            if totales["subllamadas"] >= max_subs and max_subs > 0 and "subllamadas" not in topes:
                topes.append("subllamadas")
            if "subllamadas" in topes:
                break
            mensajes.append({"role": "assistant", "content": r["texto"]})
            mensajes.append({"role": "user", "content": "Salida del REPL:\n" + (vista or "(no imprimiste nada)")})
        if final is None:  # se agotaron los topes: se le pide que conteste ya con lo que tiene
            if "subllamadas" not in topes:
                topes.append("iteraciones")
            forzada = True
            mensajes.append({"role": "user", "content": "Se agotaron los topes (%s). Responde AHORA con la mejor respuesta que puedas "
                             "con lo que has visto: solo el texto final, citando ids entre corchetes, o NO ENCONTRADO." % ", ".join(topes)})
            final = sin_codigo(llamar(mensajes, aj["rlm_modelo_raiz"])["texto"])
    finally:
        cerrar_hijo(hijo)
    return {"texto": final, "tokens_entrada": totales["tokens_entrada"], "tokens_salida": totales["tokens_salida"],
            "ms": round((time.time() - inicio) * 1000), "coste": totales["coste"], "iteraciones": len(traza),
            "subllamadas": totales["subllamadas"], "topes": topes, "forzada": forzada, "traza": traza,
            "n_docs": len(corpus), "contexto_chars": len(contexto), "prompt_raiz": prompt, "entorno_hijo": entorno_hijo}


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que ejercicio trabaja el serrato?"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    print("1) cargando el corpus (N = %d) como variable `contexto`; el modelo raiz NO lo ve..." % n)
    corpus = comun.cargar_corpus(n)
    print("2) arrancando el bucle RLM (hijo con entorno vacio y builtins restringidos)...")
    r = responder(pregunta, corpus)
    for paso in r["traza"]:
        print("3) iteracion", paso["n"], "| sub-llamadas:", len(paso["subllamadas"]), "| codigo:", corta(paso["codigo"].replace("\n", " ; "), 160))
        print("   salida:", corta(paso["salida"].replace("\n", " | "), 200))
    print("4) respuesta:", r["texto"])
    print("   iteraciones:", r["iteraciones"], "| sub-llamadas:", r["subllamadas"], "| topes:", r["topes"] or "ninguno")
    print("   tokens entrada:", r["tokens_entrada"], "| salida:", r["tokens_salida"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
