"""
buscar_vector.py: busqueda solo por SIGNIFICADO (vectores con sqlite-vec).

Entra: una pregunta y un indice creado por indexar.py.
Sale: los k fragmentos mas cercanos en significado + la respuesta del LLM.
Problema que resuelve respecto a la fase 1: entiende sinonimos ("nalgas" ->
gluteo) porque compara vectores, no palabras. Su punto flojo son los terminos
exactos y codigos ("serrato", "kettlebell"), que los vectores "difuminan".
Ejemplo (desde la raiz):  python -m fase2.buscar_vector "que levantamiento con barra sirve para desarrollar las nalgas?"
"""
import sys

import comun
from fase2.indexar import abrir_db, vector_a_bytes

TOP_K = 4


def buscar(db, pregunta):
    # La pregunta se vectoriza igual que los fragmentos; MATCH = "dame los k mas cercanos"
    vector = vector_a_bytes(comun.vectorizar(pregunta))
    filas = db.execute(
        "SELECT rowid FROM vec_chunks WHERE embedding MATCH ? AND k = ? ORDER BY distance",
        (vector, TOP_K)).fetchall()
    return [fila[0] for fila in filas]  # ids de fragmento, del mejor al peor


def responder(db, pregunta):
    contexto = ""
    for rowid in buscar(db, pregunta):
        doc_id, texto = db.execute("SELECT doc_id, texto FROM chunks WHERE id = ?", (rowid,)).fetchone()
        contexto += "[" + doc_id + "] " + texto + "\n"
    return comun.preguntar_al_llm(pregunta, contexto)


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que levantamiento con barra sirve para desarrollar las nalgas?"
    print("1) abriendo index/ragpro_24.sqlite...")
    db = abrir_db("index/ragpro_24.sqlite")
    print("2) buscando por vectores:", buscar(db, pregunta))
    r = responder(db, pregunta)
    print("3) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
