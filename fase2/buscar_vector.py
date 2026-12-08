"""
buscar_vector.py: busqueda solo por SIGNIFICADO (vectores con sqlite-vec).

Entra: una pregunta y un indice creado por indexar.py.
Sale: los top_k fragmentos mas cercanos en significado + la respuesta del LLM
(buscar() acepta un limite distinto: el hibrido le pide mas, los "candidatos").
Problema que resuelve respecto a la fase 1: entiende sinonimos ("nalgas" ->
gluteo) porque compara vectores, no palabras. Su punto flojo son los terminos
exactos y codigos ("serrato", "kettlebell"), que los vectores "difuminan".
Ejemplo (desde la raiz):  python -m fase2.buscar_vector "que levantamiento con barra sirve para desarrollar las nalgas?"
"""
import sys

import comun
from fase2.indexar import abrir_db, vector_a_bytes


def buscar(db, pregunta, aj=comun.AJUSTES, limite=None):
    # limite = cuantos resultados pide: por defecto top_k; el hibrido pide mas (candidatos)
    if limite is None:
        limite = aj["top_k"]
    # La pregunta se vectoriza igual que los fragmentos; MATCH = "dame los k mas cercanos"
    vector = vector_a_bytes(comun.vectorizar(pregunta, aj))
    filas = db.execute(
        "SELECT rowid, distance FROM vec_chunks WHERE embedding MATCH ? AND k = ? ORDER BY distance",
        (vector, limite)).fetchall()
    ids = []  # ids de fragmento, del mejor al peor
    for rowid, distancia in filas:
        # Con vectores normalizados, similitud (coseno) = 1 - distancia^2 / 2
        if aj["umbral"] == 0 or 1 - distancia ** 2 / 2 >= aj["umbral"]:
            ids.append(rowid)
    return ids


def responder(db, pregunta, aj=comun.AJUSTES):
    ids = buscar(db, pregunta, aj)
    contexto = ""
    fragmentos = []
    for rowid in ids:
        doc_id, texto = db.execute("SELECT doc_id, texto FROM chunks WHERE id = ?", (rowid,)).fetchone()
        contexto += "[" + doc_id + "] " + texto + "\n"
        fragmentos.append({"id": doc_id, "rowid": rowid, "texto": texto})
    if contexto == "":
        contexto = "(sin resultados)"
    r = comun.preguntar_al_llm(pregunta, contexto, aj)
    r["fragmentos"] = fragmentos
    r["listas"] = {"vector": ids}
    return r


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que levantamiento con barra sirve para desarrollar las nalgas?"
    print("1) abriendo index/ragpro_24.sqlite...")
    db = abrir_db("index/ragpro_24.sqlite")
    print("2) buscando por vectores:", buscar(db, pregunta))
    r = responder(db, pregunta)
    print("3) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
