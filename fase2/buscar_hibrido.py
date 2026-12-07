"""
buscar_hibrido.py: vectores + palabras, fusionados con RRF, y luego el LLM.

Entra: una pregunta y un indice creado por indexar.py.
Sale: los k mejores fragmentos de las DOS busquedas combinadas + la respuesta.
Problema que resuelve respecto a buscar_vector y buscar_lexico: cada una falla
justo donde la otra acierta (sinonimos vs terminos exactos). RRF las mezcla
sin tener que comparar puntuaciones de escalas distintas: solo usa la posicion.
Ejemplo (desde la raiz):  python -m fase2.buscar_hibrido "que levantamiento con barra sirve para desarrollar las nalgas?"
"""
import sys

import comun
from fase2.buscar_lexico import buscar as buscar_palabras
from fase2.buscar_vector import buscar as buscar_vectores
from fase2.indexar import abrir_db

TOP_K = 4


def fusionar_rrf(lista_a, lista_b):
    # Reciprocal Rank Fusion: cada lista da 1/(60 + posicion) a cada resultado.
    # Lo que sale bien en ambas listas suma dos veces y sube.
    puntos = {}
    for lista in [lista_a, lista_b]:
        for posicion, rowid in enumerate(lista):
            puntos[rowid] = puntos.get(rowid, 0) + 1 / (60 + posicion + 1)
    return sorted(puntos, key=puntos.get, reverse=True)[:TOP_K]


def buscar(db, pregunta):
    return fusionar_rrf(buscar_vectores(db, pregunta), buscar_palabras(db, pregunta))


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
    print("2) vectores:", buscar_vectores(db, pregunta), "| palabras:", buscar_palabras(db, pregunta))
    print("3) fusion RRF:", buscar(db, pregunta))
    r = responder(db, pregunta)
    print("4) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
