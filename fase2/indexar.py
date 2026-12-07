"""
indexar.py: construye la "base de datos de busqueda" en UN archivo .sqlite.

Entra: el corpus (comun.cargar_corpus) y un N opcional (cuantos documentos).
Sale: index/ragpro_N.sqlite con tres tablas: chunks (el texto), vec_chunks
(vectores, extension sqlite-vec) y fts_chunks (indice de palabras, FTS5).
Problema que resuelve respecto a la fase 1: el indice a mano no entiende
sinonimos y vive en memoria; aqui el significado (vectores) y las palabras
exactas (FTS5) quedan guardados en disco, y se indexa una sola vez.
Ejemplo (desde la raiz):  python -m fase2.indexar 24
"""
import sqlite3
import struct
import sys

import sqlite_vec

import comun


def trocear(doc):
    # Un fragmento = frases seguidas hasta ~350 caracteres. Se repite el titulo
    # en cada uno para que el fragmento tenga sentido suelto.
    trozos = []
    actual = ""
    for frase in doc["texto"].split(". "):
        if len(actual) + len(frase) > 350 and actual != "":
            trozos.append(actual)
            actual = ""
        actual += frase + ". "
    trozos.append(actual)
    return [doc["titulo"] + ". " + t.strip() for t in trozos]


def vector_a_bytes(vector):
    # sqlite-vec guarda los vectores como float32 crudos (un Float32Array de JS)
    return struct.pack("%df" % len(vector), *vector)


def abrir_db(ruta):
    db = sqlite3.connect(ruta)  # crea el archivo si no existe: toda la base de datos es ese archivo
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    return db


def indexar(n):
    ruta = "index/ragpro_%d.sqlite" % n
    db = abrir_db(ruta)
    db.execute("DROP TABLE IF EXISTS chunks")
    db.execute("DROP TABLE IF EXISTS vec_chunks")
    db.execute("DROP TABLE IF EXISTS fts_chunks")
    db.execute("CREATE TABLE chunks (id INTEGER PRIMARY KEY, doc_id TEXT, texto TEXT)")
    db.execute("CREATE VIRTUAL TABLE vec_chunks USING vec0(embedding float[1024])")
    db.execute("CREATE VIRTUAL TABLE fts_chunks USING fts5(texto, tokenize='unicode61 remove_diacritics 2')")

    fragmentos = []  # lista de [doc_id, texto]
    for doc in comun.cargar_corpus(n):
        for texto in trocear(doc):
            fragmentos.append([doc["id"], texto])

    # Vectorizamos de 32 en 32: una peticion HTTP por lote, no una por fragmento
    for i in range(0, len(fragmentos), 32):
        lote = fragmentos[i:i + 32]
        vectores = comun.vectorizar([f[1] for f in lote])
        for j in range(len(lote)):
            rowid = i + j + 1  # el mismo id en las tres tablas es el "join"
            db.execute("INSERT INTO chunks VALUES (?, ?, ?)", (rowid, lote[j][0], lote[j][1]))
            db.execute("INSERT INTO vec_chunks(rowid, embedding) VALUES (?, ?)", (rowid, vector_a_bytes(vectores[j])))
            db.execute("INSERT INTO fts_chunks(rowid, texto) VALUES (?, ?)", (rowid, lote[j][1]))
    db.commit()
    db.close()
    return ruta, len(fragmentos)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    print("1) troceando, vectorizando (Ollama) y guardando", n, "documentos...")
    ruta, total = indexar(n)
    print("2) listo:", total, "fragmentos en", ruta)
