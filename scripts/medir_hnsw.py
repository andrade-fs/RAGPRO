"""
medir_hnsw.py: mide el coste real de M, ef_construction y ef_search en vectorlite (los numeros de docs/14-hnsw.md).

Entra: index/ragpro_5000.sqlite (sus vectores; Ollama arrancado para vectorizar las 6 preguntas de comparar.py).
Sale: por consola, tiempo de construccion y tamano del .hnsw segun M y ef_construction, y ms de busqueda segun ef_search.
No toca index/: construye los indices de prueba en una carpeta temporal.
Ejemplo (desde la raiz):  python scripts/medir_hnsw.py
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, ".")
import comun
from fase2 import buscar_vector_hnsw as h
from fase2.indexar import abrir_db

CARPETA = tempfile.mkdtemp()
db = abrir_db("index/ragpro_5000.sqlite")
filas = db.execute("SELECT rowid, embedding FROM vec_chunks").fetchall()
db.close()
dimension = len(filas[0][1]) // 4
print("vectores", len(filas), "| datos crudos: %.1f MB" % (len(filas) * dimension * 4 / 1e6))


def construir(M, ef_construction):
    h.M, h.EF_CONSTRUCTION = M, ef_construction
    ruta = CARPETA + "/t.sqlite"  # solo para que el .hnsw se llame t.hnsw
    if os.path.exists(CARPETA + "/t.hnsw"):
        os.remove(CARPETA + "/t.hnsw")
    t0 = time.time()
    conexion = h.abrir_hnsw(ruta, dimension, len(filas))
    for rowid, vector in filas:
        conexion.execute("INSERT INTO hnsw_chunks(rowid, embedding) VALUES (?, ?)", (rowid, vector))
    conexion.close()
    return time.time() - t0, os.path.getsize(CARPETA + "/t.hnsw") / 1e6


for M in [4, 8, 16, 32, 64]:
    segundos = min(construir(M, 200)[0] for _ in range(2))
    print("M=%d ef_construction=200: construccion %.2f s, .hnsw %.1f MB" % (M, segundos, construir(M, 200)[1]))
for ef_construction in [20, 100, 200, 400]:
    print("M=16 ef_construction=%d: construccion %.2f s" % (ef_construction, min(construir(16, ef_construction)[0] for _ in range(2))))

construir(16, 200)
conexion = h.abrir_hnsw(CARPETA + "/t.sqlite", dimension, len(filas))
preguntas = ["que levantamiento con barra sirve para desarrollar las nalgas?", "cada cuanto conviene aflojar el ritmo de entrenamiento para recuperarme?",
             "me duelen los musculos dos dias despues de entrenar, es normal?", "que bloque combina swings con kettlebell y burpees?",
             "que ejercicio trabaja el serrato?", "que rutina usa sentadilla goblet?"]
vectores = [comun.vectorizar(p) for p in preguntas]
for ef_search in [10, 50, 100, 200, 500]:
    ms = sum(h.mediana_ms(lambda: h.buscar(conexion, v, comun.AJUSTES, None, ef_search))[1] for v in vectores) / len(vectores)
    print("ef_search=%d: %.3f ms (media de 6 preguntas)" % (ef_search, ms))
