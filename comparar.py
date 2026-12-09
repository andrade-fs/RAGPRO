"""
comparar.py: los 6 enfoques (con la fase 3, RLM), con las MISMAS 6 preguntas, con N = 24, 500 y 5000 docs.
Con `demo2` usa el corpus realista (data/demo2/, 37 docs fijos) y 2 preguntas mas que solo tienen sentido con documentos densos.

Entra: nada (usa fase1/, fase2/ y fase3/; indexa solo la primera vez, queda en index/ragpro.sqlite). Argumentos opcionales:
       `python comparar.py rlm` solo la fila RLM; `python comparar.py rlm 500` solo RLM con N = 500;
       `python comparar.py hnsw` solo la comparacion de busqueda vectorial (fuerza bruta vs HNSW, sin LLM: solo vectoriza la pregunta);
       `python comparar.py demo2` el corpus realista (se puede combinar: `python comparar.py rlm demo2`).
Sale: una tabla por enfoque y por N: tokens de entrada, ms, coste y acierto (y, para RLM, iteraciones y sub-llamadas).
Ademas guarda lo medido en runs/comparar_demo.json (o runs/comparar_demo2.json): la pantalla web lo muestra (GET /api/comparativa).
Una ejecucion parcial (`rlm`, `hnsw`, un N) solo actualiza sus filas y deja las demas como estaban, cada una con su fecha.
Al final, una segunda tabla: la busqueda vectorial con fuerza bruta (sqlite-vec) frente a HNSW (vectorlite): ms SOLO de la busqueda,
acierto (el documento esperado esta en el top-k) y en cuantas preguntas coincide el top-k de las dos.
RLM no es determinista y es la fase mas cara: cada pregunta se lanza 2 veces (el acierto de RLM es sobre 12, no sobre 6)
y cada traza se guarda en runs/ (ignorado por git) para poder leerla despues.
Problema que resuelve: decidir con numeros. Muestra que "todo en el prompt"
revienta al crecer N (no cabe), que el indice local falla con sinonimos, y que
el hibrido acierta en los dos casos. Acierto = la respuesta cita el id esperado.
OJO: hace ~80 llamadas al LLM (sin RLM) y vectoriza ~5500 docs la primera vez (minutos). Con RLM suma ~12 consultas por N,
cada una con varias llamadas encadenadas: puede tardar mucho mas y costar mas.
Ejemplo (desde la raiz):  python comparar.py
"""
import json
import os
import sys
import time

import comun
from fase1 import a_todo_en_el_prompt, b_indice_local
from fase2 import buscar_hibrido, buscar_lexico, buscar_vector, buscar_vector_hnsw
from fase2.indexar import abrir_db, ficha_indice, indexar
from fase3 import rlm

# [pregunta, id del documento que debe citar]. 3 con sinonimos/parafrasis, 3 con terminos exactos.
PREGUNTAS = [
    ["que levantamiento con barra sirve para desarrollar las nalgas?", "e09"],
    ["cada cuanto conviene aflojar el ritmo de entrenamiento para recuperarme?", "r05"],
    ["me duelen los musculos dos dias despues de entrenar, es normal?", "n06"],
    ["que bloque combina swings con kettlebell y burpees?", "r04"],
    ["que ejercicio trabaja el serrato?", "e08"],
    ["que rutina usa sentadilla goblet?", "r01"],
]
# Solo para demo2: la respuesta esta enterrada en el parrafo 5 de un documento largo, o hay dos documentos que se contradicen
PREGUNTAS_DEMO2 = [
    ["como puedo estimar cuanto levantaria en una sola repeticion sin hacer el maximo real?", "g01"],
    ["cuantas personas caben a la vez en la sala de peso libre?", "b01"],
]
ENFOQUES = ["a) todo en el prompt", "b) indice local", "c) solo vectores", "d) solo lexico", "e) hibrido", "f) RLM (fase 3)"]
TAMANOS = [24, 500, 5000]
REPETICIONES = {"f": 2}  # RLM no es determinista: cada pregunta, 2 veces. El resto, 1 (la busqueda si es determinista)
SOLO_RLM = "rlm" in sys.argv[1:]
SOLO_HNSW = "hnsw" in sys.argv[1:]
DEMO2 = "demo2" in sys.argv[1:]
for argumento in sys.argv[1:]:
    if argumento.isdigit():
        TAMANOS = [int(argumento)]
if DEMO2:
    TAMANOS = [0]  # corpus fijo: no hay N
    PREGUNTAS = PREGUNTAS + PREGUNTAS_DEMO2

filas = []
filas_hnsw = []
for n in TAMANOS:
    etiqueta = "demo2" if DEMO2 else str(n)
    print("== N =", etiqueta)
    print("1) generando corpus e indices...")
    corpus = comun.cargar_demo2() if DEMO2 else comun.cargar_corpus(n)
    clave = "demo2" if DEMO2 else comun.clave_indice("demo", n)
    if not SOLO_RLM:
        indice_local = b_indice_local.construir_indice(corpus)
        if ficha_indice(clave) is None:
            t0 = time.time()
            indexar(clave, corpus)
            print("   indexado en %.0f s (solo la primera vez)" % (time.time() - t0))
        db = abrir_db()

    for enfoque in ENFOQUES:
        if (SOLO_RLM and enfoque[0] != "f") or SOLO_HNSW:
            continue
        print("2) probando", enfoque, "...")
        tokens = 0
        ms = 0
        coste = 0
        aciertos = 0
        salida = 0
        iteraciones = 0
        subllamadas = 0
        no_cabe = False
        intentos = 0
        for pregunta, esperado in [p for p in PREGUNTAS for _ in range(REPETICIONES.get(enfoque[0], 1))]:
            intentos += 1
            t0 = time.time()
            try:
                if enfoque[0] == "f":
                    r = rlm.responder(pregunta, corpus)
                    iteraciones += r["iteraciones"]
                    subllamadas += r["subllamadas"]
                    os.makedirs("runs", exist_ok=True)  # la traza completa, por si hay que explicar un fallo
                    json.dump(r, open("runs/rlm_N%s_%d.json" % (etiqueta, intentos), "w", encoding="utf-8"), indent=1)
                elif enfoque[0] == "a":
                    r = a_todo_en_el_prompt.responder(pregunta, corpus)
                elif enfoque[0] == "b":
                    r = b_indice_local.responder(pregunta, corpus, indice_local)
                elif enfoque[0] == "c":
                    r = buscar_vector.responder(db, clave, pregunta)
                elif enfoque[0] == "d":
                    r = buscar_lexico.responder(db, clave, pregunta)
                else:
                    r = buscar_hibrido.responder(db, clave, pregunta)
            except Exception as error:
                print("   error:", error)
                r = {"texto": "", "tokens_entrada": 0, "coste": 0}
            tokens += r["tokens_entrada"]  # en RLM ya son los TOTALES (modelo raiz + sub-llamadas)
            salida += r.get("tokens_salida", 0)
            coste += r["coste"]
            ms += round((time.time() - t0) * 1000)  # incluye la busqueda, no solo el LLM
            if r.get("no_cabe"):
                no_cabe = True
            if esperado in r["texto"]:
                aciertos += 1
        filas.append([enfoque, etiqueta, tokens // intentos, ms // intentos, coste / intentos * len(PREGUNTAS), aciertos, no_cabe, intentos, iteraciones / intentos,
                      subllamadas / intentos, salida // intentos])
    if not SOLO_RLM:
        # Busqueda vectorial: fuerza bruta vs HNSW, misma pregunta y mismo vector (sin LLM)
        ms_bruta, ms_hnsw, ok_bruta, ok_hnsw, coinciden = 0, 0, 0, 0, 0
        for pregunta, esperado in PREGUNTAS:
            r = buscar_vector_hnsw.comparar(clave, pregunta)
            ms_bruta += r["fuerza_bruta"]["ms"]
            ms_hnsw += r["hnsw"]["ms"]
            coinciden += r["coincide"]
            for tipo in ["fuerza_bruta", "hnsw"]:
                docs = [db.execute("SELECT doc_id FROM %s WHERE id = ?" % comun.tablas(clave)["chunks"], (i,)).fetchone()[0] for i in r[tipo]["ids"]]
                if tipo == "fuerza_bruta":
                    ok_bruta += esperado in docs
                else:
                    ok_hnsw += esperado in docs
        filas_hnsw.append([etiqueta, r["vectores"], ms_bruta / len(PREGUNTAS), ms_hnsw / len(PREGUNTAS), ok_bruta, ok_hnsw, coinciden, len(PREGUNTAS)])
        db.close()

if not SOLO_HNSW:
    print()
    print("%-22s %5s %12s %9s %8s %12s %8s %6s %6s" % ("enfoque", "N", "tok entrada", "tok salida", "ms/preg", "coste %d preg" % len(PREGUNTAS), "acierto", "iter", "subs"))
    print("-" * 100)
    for f in filas:
        es_rlm = f[0][0] == "f"
        if f[6]:
            print("%-22s %5s %12s %9s %8s %12s %8s" % (f[0], f[1], "~%d" % f[2], "-", "-", "-", "no cabe"))
        else:
            print("%-22s %5s %12d %9d %8d %12s %8s %6s %6s" % (f[0], f[1], f[2], f[10], f[3], "$%.4f" % f[4], "%d/%d" % (f[5], f[7]),
                  "%.1f" % f[8] if es_rlm else "-", "%.1f" % f[9] if es_rlm else "-"))

if filas_hnsw:
    print()
    print("Busqueda vectorial, solo el paso de busqueda (mediana de %d repeticiones por pregunta, media de las preguntas)" % buscar_vector_hnsw.REPETICIONES)
    print("%-6s %9s %14s %10s %8s %13s %11s %12s" % ("N", "vectores", "ms fza.bruta", "ms HNSW", "x", "acierto bruta", "acierto HNSW", "top-k igual"))
    print("-" * 90)
    for f in filas_hnsw:
        print("%-6s %9d %14.3f %10.3f %7.1fx %13s %11s %12s" % (f[0], f[1], f[2], f[3], f[2] / f[3], "%d/%d" % (f[4], f[7]), "%d/%d" % (f[5], f[7]), "%d/%d" % (f[6], f[7])))


# Guardar lo medido (la pantalla lo lee en GET /api/comparativa). Una ejecucion parcial solo sustituye sus propias filas.
ruta_json = "runs/comparar_%s.json" % ("demo2" if DEMO2 else "demo")
try:
    guardado = json.load(open(ruta_json, encoding="utf-8"))
except (OSError, ValueError):
    guardado = {}
hoy = time.strftime("%Y-%m-%d %H:%M:%S")
por_clave = {(f["enfoque"], f["n"]): f for f in guardado.get("filas", [])}
for f in filas:
    por_clave[(f[0], f[1])] = {"enfoque": f[0], "n": f[1], "tokens_entrada": f[2], "tokens_salida": f[10], "ms": f[3], "coste": f[4], "aciertos": f[5],
                               "intentos": f[7], "preguntas": len(PREGUNTAS), "no_cabe": f[6], "iteraciones": f[8], "subllamadas": f[9], "fecha": hoy}
hnsw_por_n = {f["n"]: f for f in guardado.get("hnsw", [])}
for f in filas_hnsw:
    hnsw_por_n[f[0]] = {"n": f[0], "vectores": f[1], "ms_fuerza_bruta": f[2], "ms_hnsw": f[3], "acierto_fuerza_bruta": f[4], "acierto_hnsw": f[5],
                        "coinciden": f[6], "preguntas": f[7], "fecha": hoy}
if filas or filas_hnsw:
    os.makedirs("runs", exist_ok=True)
    json.dump({"corpus": "demo2" if DEMO2 else "demo", "filas": list(por_clave.values()), "hnsw": list(hnsw_por_n.values())},
              open(ruta_json, "w", encoding="utf-8"), indent=1)
    print("\nGuardado en", ruta_json)
