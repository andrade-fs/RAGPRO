"""
buscar_lexico.py: busqueda solo por PALABRAS (FTS5 de SQLite, SQL puro).

Entra: una pregunta y un indice creado por indexar.py.
Sale: los top_k fragmentos con mejor puntuacion BM25 + la respuesta del LLM
(buscar() acepta un limite distinto: el hibrido le pide mas, los "candidatos").
Problema que resuelve respecto a la fase 1: es el indice invertido de verdad
(tokenizador, tildes, ranking BM25) sin escribirlo a mano. Acierta con terminos
exactos y codigos, pero no entiende sinonimos: "nalgas" no encuentra "gluteo".
Ejemplo (desde la raiz):  python -m fase2.buscar_lexico "que ejercicio trabaja el serrato?"
"""
import sys

import comun
from fase2.indexar import abrir_db


def buscar(db, pregunta, aj=comun.AJUSTES, limite=None):
    # limite = cuantos resultados pide: por defecto top_k; el hibrido pide mas (candidatos)
    if limite is None:
        limite = aj["top_k"]
    # FTS5 pide una sintaxis: palabra1 OR palabra2 OR ... (las comillas evitan errores)
    palabras = []
    for p in pregunta.replace("?", " ").replace(",", " ").split():
        if len(p) >= 4:
            palabras.append('"' + p.replace('"', "") + '"')
    if palabras == []:
        return []
    filas = db.execute(
        "SELECT rowid FROM fts_chunks WHERE fts_chunks MATCH ? ORDER BY bm25(fts_chunks) LIMIT ?",
        (" OR ".join(palabras), limite)).fetchall()
    return [fila[0] for fila in filas]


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
    r["listas"] = {"lexico": ids}
    return r


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que ejercicio trabaja el serrato?"
    print("1) abriendo index/ragpro_24.sqlite...")
    db = abrir_db("index/ragpro_24.sqlite")
    print("2) buscando por palabras (FTS5):", buscar(db, pregunta))
    r = responder(db, pregunta)
    print("3) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
