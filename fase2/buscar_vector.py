"""
buscar_vector.py: busqueda solo por SIGNIFICADO (vectores con sqlite-vec).

Entra: la conexion, la clave del indice ("demo24"...) y una pregunta; el indice lo crea indexar.py.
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


def buscar(db, clave, pregunta, aj=comun.AJUSTES, limite=None):
    # limite = cuantos resultados pide: por defecto top_k; el hibrido pide mas (candidatos)
    if limite is None:
        limite = aj["top_k"]
    # La pregunta se vectoriza igual que los fragmentos; MATCH = "dame los k mas cercanos"
    vector = vector_a_bytes(comun.vectorizar(pregunta, aj))
    filas = db.execute(
        "SELECT rowid, distance FROM %s WHERE embedding MATCH ? AND k = ? ORDER BY distance" % comun.tablas(clave)["vec"],
        (vector, limite)).fetchall()
    ids = []  # ids de fragmento, del mejor al peor
    for rowid, distancia in filas:
        # Con vectores normalizados, similitud (coseno) = 1 - distancia^2 / 2
        if aj["umbral"] == 0 or 1 - distancia ** 2 / 2 >= aj["umbral"]:
            ids.append(rowid)
    return ids


def responder(db, clave, pregunta, aj=comun.AJUSTES):
    ids = buscar(db, clave, pregunta, aj)
    contexto = ""
    fragmentos = []
    for rowid in ids:
        doc_id, texto = db.execute("SELECT doc_id, texto FROM %s WHERE id = ?" % comun.tablas(clave)["chunks"], (rowid,)).fetchone()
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
    print("1) abriendo index/ragpro.sqlite (indice demo24)...")
    db = abrir_db()
    print("2) buscando por vectores:", buscar(db, "demo24", pregunta))
    r = responder(db, "demo24", pregunta)
    print("3) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
