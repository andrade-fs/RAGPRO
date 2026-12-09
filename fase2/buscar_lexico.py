"""
buscar_lexico.py: busqueda solo por PALABRAS (FTS5 de SQLite, SQL puro).

Entra: la conexion, la clave del indice ("demo24"...) y una pregunta; el indice lo crea indexar.py.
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


def buscar(db, clave, pregunta, aj=comun.AJUSTES, limite=None):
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
        "SELECT rowid FROM {0} WHERE {0} MATCH ? ORDER BY bm25({0}) LIMIT ?".format(comun.tablas(clave)["fts"]),
        (" OR ".join(palabras), limite)).fetchall()
    return [fila[0] for fila in filas]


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
    r["listas"] = {"lexico": ids}
    return r


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que ejercicio trabaja el serrato?"
    print("1) abriendo index/ragpro.sqlite (indice demo24)...")
    db = abrir_db()
    print("2) buscando por palabras (FTS5):", buscar(db, "demo24", pregunta))
    r = responder(db, "demo24", pregunta)
    print("3) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
