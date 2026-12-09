"""
buscar_vector_hnsw.py: la misma busqueda por SIGNIFICADO, pero con un indice HNSW real (vectorlite + hnswlib).

Entra: una pregunta y un indice creado por indexar.py (reutiliza los vectores que ya estan en vec_chunks: no re-vectoriza nada).
Sale: los top_k ids de fragmento mas cercanos y lo que tardo SOLO el paso de busqueda, para poder compararlo con la fuerza bruta.
Problema que resuelve: sqlite-vec (buscar_vector.py) compara la pregunta contra TODOS los vectores (fuerza bruta): el coste
crece lineal con N. HNSW es un grafo por capas que salta hacia los vecinos cercanos sin mirarlo todo: es APROXIMADO (puede
dejarse un vecino) pero el coste crece casi logaritmico. A N<=5000 apenas se nota (ver docs/14-hnsw.md); compensa con millones.
Dependencia nueva SOLO para esta comparacion: vectorlite-py + apsw (vectorlite necesita SQLite >= 3.38 y el sqlite3 de Python
suele ser mas viejo; apsw trae el suyo). El indice HNSW vive aparte, en index/ragpro_N.hnsw; vec_chunks no se toca.
Ejemplo (desde la raiz):  python -m fase2.buscar_vector_hnsw "que levantamiento con barra sirve para desarrollar las nalgas?"
"""
import os
import sys
import time

import apsw
import vectorlite_py

import comun
from fase2.indexar import abrir_db, vector_a_bytes

# Parametros propios de HNSW (se dejan con su nombre tecnico; ver docs/14-hnsw.md)
M = 16                # vecinos por nodo en el grafo: mas M = mas precision y mas memoria
EF_CONSTRUCTION = 200  # cuanto explora al INSERTAR cada vector: mas = grafo mejor, construccion mas lenta
EF_SEARCH = 50        # cuantos candidatos explora al BUSCAR: mas = mas acierto, mas lento (debe ser >= k)
REPETICIONES = 20     # una busqueda dura microsegundos: se repite y se toma la mediana para que el ms sea estable


def ruta_hnsw(ruta_sqlite):
    return ruta_sqlite.replace(".sqlite", ".hnsw")


def abrir_hnsw(ruta_sqlite, dimension, max_elementos):
    # Base en memoria: lo unico que importa es el archivo .hnsw (vectorlite lo carga si existe y lo guarda al cerrar)
    db = apsw.Connection(":memory:")
    db.enable_load_extension(True)
    db.load_extension(vectorlite_py.vectorlite_path())
    db.execute("CREATE VIRTUAL TABLE hnsw_chunks USING vectorlite(embedding float32[%d] cosine, "
               "hnsw(max_elements=%d, M=%d, ef_construction=%d), '%s')" % (dimension, max_elementos, M, EF_CONSTRUCTION, ruta_hnsw(ruta_sqlite)))
    return db


def construir(ruta_sqlite):
    # Lee los vectores YA guardados en vec_chunks (mismo modelo, misma dimension) y los mete en el grafo HNSW
    origen = abrir_db(ruta_sqlite)
    filas = origen.execute("SELECT rowid, embedding FROM vec_chunks").fetchall()
    origen.close()
    if os.path.exists(ruta_hnsw(ruta_sqlite)):
        os.remove(ruta_hnsw(ruta_sqlite))
    hnsw = abrir_hnsw(ruta_sqlite, len(filas[0][1]) // 4, len(filas))  # float32 = 4 bytes por numero
    for rowid, vector in filas:  # el mismo rowid que en chunks: es el "join"
        hnsw.execute("INSERT INTO hnsw_chunks(rowid, embedding) VALUES (?, ?)", (rowid, vector))
    hnsw.close()  # al cerrar, vectorlite escribe el .hnsw
    return len(filas)


def abrir(ruta_sqlite):
    # Abre el indice HNSW de ese .sqlite; lo construye si falta o si el .sqlite es mas nuevo (se reindexo).
    # Devuelve (conexion, segundos_construccion): 0 si ya existia.
    segundos = 0
    ruta = ruta_hnsw(ruta_sqlite)
    if not os.path.exists(ruta) or os.path.getmtime(ruta) < os.path.getmtime(ruta_sqlite):
        t0 = time.time()
        construir(ruta_sqlite)
        segundos = time.time() - t0
    origen = abrir_db(ruta_sqlite)
    total, = origen.execute("SELECT count(*) FROM vec_chunks").fetchone()
    dimension = len(origen.execute("SELECT embedding FROM vec_chunks LIMIT 1").fetchone()[0]) // 4
    origen.close()
    return abrir_hnsw(ruta_sqlite, dimension, total), segundos


def buscar(hnsw, vector, aj=comun.AJUSTES, limite=None, ef_search=EF_SEARCH):
    # Igual que buscar_vector.buscar, pero recibe el vector ya calculado (asi se mide solo la busqueda)
    if limite is None:
        limite = aj["top_k"]
    filas = hnsw.execute("SELECT rowid, distance FROM hnsw_chunks WHERE knn_search(embedding, knn_param(?, ?, ?)) ORDER BY distance",
                         (vector_a_bytes(vector), limite, max(ef_search, limite))).fetchall()
    # distancia coseno = 1 - similitud
    return [rowid for rowid, distancia in filas if aj["umbral"] == 0 or 1 - distancia >= aj["umbral"]]


def buscar_fuerza_bruta(db, vector, aj=comun.AJUSTES, limite=None):
    # La MISMA consulta que fase2/buscar_vector.py (sqlite-vec), duplicada aqui solo para poder medir
    # la busqueda sin contar la llamada a Ollama que vectoriza la pregunta
    if limite is None:
        limite = aj["top_k"]
    filas = db.execute("SELECT rowid, distance FROM vec_chunks WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                       (vector_a_bytes(vector), limite)).fetchall()
    return [rowid for rowid, distancia in filas if aj["umbral"] == 0 or 1 - distancia ** 2 / 2 >= aj["umbral"]]


def mediana_ms(funcion):
    tiempos = []
    for _ in range(REPETICIONES + 1):  # la primera (calentar caches) se descarta
        t0 = time.perf_counter()
        ids = funcion()
        tiempos.append((time.perf_counter() - t0) * 1000)
    return ids, sorted(tiempos[1:])[REPETICIONES // 2]


def comparar(ruta_sqlite, pregunta, aj=comun.AJUSTES, ef_search=EF_SEARCH):
    # Misma pregunta, mismo vector, las dos busquedas: ids, ms de cada una y si el top-k coincide.
    # ef_search se puede cambiar en cada llamada (no hace falta reconstruir el indice)
    vector = comun.vectorizar(pregunta, aj)
    hnsw, construccion = abrir(ruta_sqlite)
    db = abrir_db(ruta_sqlite)
    try:
        bruta, ms_bruta = mediana_ms(lambda: buscar_fuerza_bruta(db, vector, aj))
        aprox, ms_hnsw = mediana_ms(lambda: buscar(hnsw, vector, aj, None, ef_search))
        total, = db.execute("SELECT count(*) FROM vec_chunks").fetchone()
    finally:
        db.close()
        hnsw.close()
    return {"fuerza_bruta": {"ids": bruta, "ms": ms_bruta}, "hnsw": {"ids": aprox, "ms": ms_hnsw},
            "coincide": bruta == aprox, "mismo_conjunto": set(bruta) == set(aprox),
            "vectores": total, "ef_search": ef_search, "construccion_s": round(construccion, 2)}


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que levantamiento con barra sirve para desarrollar las nalgas?"
    print("1) comparando fuerza bruta (sqlite-vec) y HNSW (vectorlite) en index/ragpro_24.sqlite...")
    r = comparar("index/ragpro_24.sqlite", pregunta)
    print("2) fuerza bruta:", r["fuerza_bruta"]["ids"], "| %.3f ms" % r["fuerza_bruta"]["ms"])
    print("3) HNSW:        ", r["hnsw"]["ids"], "| %.3f ms" % r["hnsw"]["ms"])
    print("   mismo top-k:", r["coincide"], "| vectores:", r["vectores"])
