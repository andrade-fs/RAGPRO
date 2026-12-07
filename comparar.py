"""
comparar.py: los 5 enfoques, con las MISMAS 6 preguntas, con N = 24, 500 y 5000 docs.

Entra: nada (usa fase1/ y fase2/; indexa solo la primera vez, queda en index/).
Sale: una tabla por enfoque y por N: tokens de entrada, ms, coste y acierto.
Problema que resuelve: decidir con numeros. Muestra que "todo en el prompt"
revienta al crecer N (no cabe), que el indice local falla con sinonimos, y que
el hibrido acierta en los dos casos. Acierto = la respuesta cita el id esperado.
OJO: hace ~80 llamadas al LLM y vectoriza ~5500 docs la primera vez (minutos).
Ejemplo (desde la raiz):  python comparar.py
"""
import os
import time

import comun
from fase1 import a_todo_en_el_prompt, b_indice_local
from fase2 import buscar_hibrido, buscar_lexico, buscar_vector
from fase2.indexar import abrir_db, indexar

# [pregunta, id del documento que debe citar]. 3 con sinonimos/parafrasis, 3 con terminos exactos.
PREGUNTAS = [
    ["que levantamiento con barra sirve para desarrollar las nalgas?", "e09"],
    ["cada cuanto conviene aflojar el ritmo de entrenamiento para recuperarme?", "r05"],
    ["me duelen los musculos dos dias despues de entrenar, es normal?", "n06"],
    ["que bloque combina swings con kettlebell y burpees?", "r04"],
    ["que ejercicio trabaja el serrato?", "e08"],
    ["que rutina usa sentadilla goblet?", "r01"],
]
ENFOQUES = ["a) todo en el prompt", "b) indice local", "c) solo vectores", "d) solo lexico", "e) hibrido"]
TAMANOS = [24, 500, 5000]

filas = []
for n in TAMANOS:
    print("== N =", n)
    print("1) generando corpus e indices...")
    corpus = comun.cargar_corpus(n)
    indice_local = b_indice_local.construir_indice(corpus)
    ruta = "index/ragpro_%d.sqlite" % n
    if not os.path.exists(ruta):
        t0 = time.time()
        indexar(ruta, corpus)
        print("   indexado en %.0f s (solo la primera vez)" % (time.time() - t0))
    db = abrir_db(ruta)

    for enfoque in ENFOQUES:
        print("2) probando", enfoque, "...")
        tokens = 0
        ms = 0
        coste = 0
        aciertos = 0
        no_cabe = False
        for pregunta, esperado in PREGUNTAS:
            t0 = time.time()
            try:
                if enfoque[0] == "a":
                    r = a_todo_en_el_prompt.responder(pregunta, corpus)
                elif enfoque[0] == "b":
                    r = b_indice_local.responder(pregunta, corpus, indice_local)
                elif enfoque[0] == "c":
                    r = buscar_vector.responder(db, pregunta)
                elif enfoque[0] == "d":
                    r = buscar_lexico.responder(db, pregunta)
                else:
                    r = buscar_hibrido.responder(db, pregunta)
            except Exception as error:
                print("   error:", error)
                r = {"texto": "", "tokens_entrada": 0, "coste": 0}
            tokens += r["tokens_entrada"]
            coste += r["coste"]
            ms += round((time.time() - t0) * 1000)  # incluye la busqueda, no solo el LLM
            if r.get("no_cabe"):
                no_cabe = True
            if esperado in r["texto"]:
                aciertos += 1
        n_preg = len(PREGUNTAS)
        filas.append([enfoque, n, tokens // n_preg, ms // n_preg, coste, aciertos, no_cabe])
    db.close()

print()
print("%-22s %5s %12s %8s %12s %8s" % ("enfoque", "N", "tokens/preg", "ms/preg", "coste 6 preg", "acierto"))
print("-" * 73)
for f in filas:
    if f[6]:
        print("%-22s %5d %12s %8s %12s %8s" % (f[0], f[1], "~%d" % f[2], "-", "-", "no cabe"))
    else:
        print("%-22s %5d %12d %8d %12s %8s" % (f[0], f[1], f[2], f[3], "$%.4f" % f[4], "%d/6" % f[5]))
