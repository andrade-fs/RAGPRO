"""
indexar.py: construye la "base de datos de busqueda" en UN archivo .sqlite (el mismo para todos los indices).

Entra: la clave del indice ("demo24", "demo2"...), un corpus (lista de documentos) y los ajustes (tamano de fragmento,
solape, modelo de embeddings); por consola, un N opcional. Necesita Ollama arrancado (vectoriza cada fragmento).
Sale: en index/ragpro.sqlite, tres tablas con el prefijo de la clave: <clave>_chunks (el texto), <clave>_vec
(vectores, extension sqlite-vec) y <clave>_fts (indice de palabras, FTS5), mas una fila en indices_meta (la "ficha").
Problema que resuelve respecto a la fase 1: el indice a mano no entiende
sinonimos y vive en memoria; aqui el significado (vectores) y las palabras
exactas (FTS5) quedan guardados en disco, y se indexa una sola vez.
Ejemplo (desde la raiz):  python -m fase2.indexar 24
"""
import os
import sqlite3
import struct
import sys
import time

import sqlite_vec

import comun


def trocear(doc, aj=comun.AJUSTES):
    # Un fragmento = frases seguidas hasta ~350 caracteres (ajuste "fragmento"). Se repite
    # el titulo en cada uno para que el fragmento tenga sentido suelto.
    trozos = []
    actual = ""
    for frase in doc["texto"].split(". "):
        if len(actual) + len(frase) > aj["fragmento"] and actual != "":
            trozos.append(actual)
            # Solape: la ultima frase se repite al principio del siguiente fragmento
            # (si cabe en "solape" caracteres), para no cortar una idea justo en el borde
            ultima = actual.strip().split(". ")[-1]
            actual = ultima + ". " if len(ultima) <= aj["solape"] else ""
        actual += frase + ". "
    trozos.append(actual)
    return [doc["titulo"] + ". " + t.strip() for t in trozos]


def vector_a_bytes(vector):
    # sqlite-vec guarda los vectores como float32 crudos (un Float32Array de JS)
    return struct.pack("%df" % len(vector), *vector)


def abrir_db(ruta=comun.DB_RUTA):
    # Una sola base para todos los indices; crea el archivo (y la carpeta index/, que no viene en el repo) si no existe
    if ruta != ":memory:":
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    db = sqlite3.connect(ruta, timeout=30)  # timeout: si otro hilo esta escribiendo, espera en vez de fallar
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    # indices_meta: una fila por indice (lo que antes era index/estado.json). hnsw_de = el indexado_en con el que se construyo el .hnsw
    db.execute("CREATE TABLE IF NOT EXISTS indices_meta (clave TEXT PRIMARY KEY, firma TEXT, fragmento INTEGER, solape INTEGER, "
               "modelo_emb TEXT, fragmentos INTEGER, dimension INTEGER, segundos REAL, fecha TEXT, indexado_en REAL, "
               "hnsw_de REAL, hnsw_m INTEGER, hnsw_ef_construction INTEGER)")
    return db


def ficha_indice(clave, ruta=comun.DB_RUTA):
    # La fila de indices_meta de esa clave como dict, o None si ese indice no existe (sin crear la base si falta)
    if ruta != ":memory:" and not os.path.exists(ruta):
        return None
    db = abrir_db(ruta)
    try:
        db.row_factory = sqlite3.Row
        fila = db.execute("SELECT * FROM indices_meta WHERE clave = ?", (clave,)).fetchone()
        return dict(fila) if fila else None
    finally:
        db.close()


def leer_fichas(ruta=comun.DB_RUTA):
    # TODAS las filas de indices_meta como lista de dicts, por clave (si la base aun no existe, lista vacia). La usan el servidor MCP y /api/indices
    if ruta != ":memory:" and not os.path.exists(ruta):
        return []
    db = abrir_db(ruta)
    try:
        db.row_factory = sqlite3.Row
        return [dict(fila) for fila in db.execute("SELECT * FROM indices_meta ORDER BY clave")]
    finally:
        db.close()


def indexar(clave, corpus, aj=comun.AJUSTES, avisar=None, firma=None, ruta=comun.DB_RUTA):
    # avisar(hechos, total) es un callback (como onProgress en JS): la UI lo usa para la barra
    t = comun.tablas(clave)
    inicio = time.time()
    fragmentos = []  # lista de [doc_id, texto]
    for doc in corpus:
        for texto in trocear(doc, aj):
            fragmentos.append([doc["id"], texto])

    # Primero se vectoriza TODO (lo lento, de 32 en 32: una peticion HTTP por lote) sin tocar la base;
    # luego se escribe en una sola transaccion corta. Asi, indexar una fuente no bloquea las consultas a las demas.
    vectores = []
    for i in range(0, len(fragmentos), 32):
        vectores += comun.vectorizar([f[1] for f in fragmentos[i:i + 32]], aj)
        if avisar:
            avisar(len(vectores), len(fragmentos))
    # La dimension del vector depende del modelo de embeddings: se mide con un texto de prueba
    dimension = len(vectores[0]) if vectores else len(comun.vectorizar("prueba", aj))

    db = abrir_db(ruta)
    try:
        db.execute("BEGIN")
        for tabla in [t["chunks"], t["vec"], t["fts"]]:  # reindexar = recrear SOLO las tablas de esta clave
            db.execute("DROP TABLE IF EXISTS " + tabla)
        db.execute("CREATE TABLE %s (id INTEGER PRIMARY KEY, doc_id TEXT, texto TEXT)" % t["chunks"])
        db.execute("CREATE VIRTUAL TABLE %s USING vec0(embedding float[%d])" % (t["vec"], dimension))
        db.execute("CREATE VIRTUAL TABLE %s USING fts5(texto, tokenize='unicode61 remove_diacritics 2')" % t["fts"])
        for i, (doc_id, texto) in enumerate(fragmentos):
            rowid = i + 1  # el mismo id en las tres tablas es el "join"
            db.execute("INSERT INTO %s VALUES (?, ?, ?)" % t["chunks"], (rowid, doc_id, texto))
            db.execute("INSERT INTO %s(rowid, embedding) VALUES (?, ?)" % t["vec"], (rowid, vector_a_bytes(vectores[i])))
            db.execute("INSERT INTO %s(rowid, texto) VALUES (?, ?)" % t["fts"], (rowid, texto))
        # firma None = "la del corpus actual" (la ficha la completa quien sabe calcularla: servidor.py)
        db.execute("INSERT OR REPLACE INTO indices_meta (clave, firma, fragmento, solape, modelo_emb, fragmentos, dimension, segundos, fecha, indexado_en) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (clave, firma, aj["fragmento"], aj["solape"], aj["modelo_emb"], len(fragmentos), dimension,
                    round(time.time() - inicio, 1), time.strftime("%Y-%m-%d %H:%M"), time.time()))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    finally:
        db.close()
    return len(fragmentos)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    print("1) troceando, vectorizando (Ollama) y guardando", n, "documentos...")
    total = indexar(comun.clave_indice("demo", n), comun.cargar_corpus(n))
    print("2) listo:", total, "fragmentos")
