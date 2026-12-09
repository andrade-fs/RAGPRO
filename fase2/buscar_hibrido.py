"""
buscar_hibrido.py: vectores + palabras, fusionados con RRF, y luego el LLM.

Entra: la conexion, la clave del indice ("demo24"...) y una pregunta; el indice lo crea indexar.py.
Sale: los top_k mejores fragmentos de las DOS busquedas combinadas + la respuesta.
Cada buscador aporta primero "candidatos" resultados (20), no top_k (4): asi el RRF tiene de donde elegir.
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


def fusionar_rrf(lista_a, lista_b, aj=comun.AJUSTES):
    # Reciprocal Rank Fusion: cada lista da 1/(rrf + posicion), con rrf = 60 por defecto, a cada resultado.
    # Lo que sale bien en ambas listas suma dos veces y sube.
    puntos = {}
    for lista in [lista_a, lista_b]:
        for posicion, rowid in enumerate(lista):
            puntos[rowid] = puntos.get(rowid, 0) + 1 / (aj["rrf"] + posicion + 1)
    return sorted(puntos, key=puntos.get, reverse=True)[:aj["top_k"]]


def buscar(db, clave, pregunta, aj=comun.AJUSTES):
    # Cada buscador aporta "candidatos" resultados (20), y la fusion se queda con los top_k mejores:
    # si cada uno aportara solo top_k, el RRF casi no tendria de donde elegir
    return fusionar_rrf(buscar_vectores(db, clave, pregunta, aj, aj["candidatos"]),
                        buscar_palabras(db, clave, pregunta, aj, aj["candidatos"]), aj)


def responder(db, clave, pregunta, aj=comun.AJUSTES):
    por_vector = buscar_vectores(db, clave, pregunta, aj, aj["candidatos"])
    por_palabras = buscar_palabras(db, clave, pregunta, aj, aj["candidatos"])
    ids = fusionar_rrf(por_vector, por_palabras, aj)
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
    r["listas"] = {"vector": por_vector, "lexico": por_palabras, "fusion RRF": ids}
    return r


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que levantamiento con barra sirve para desarrollar las nalgas?"
    print("1) abriendo index/ragpro.sqlite (indice demo24)...")
    db = abrir_db()
    print("2) vectores:", buscar_vectores(db, "demo24", pregunta), "| palabras:", buscar_palabras(db, "demo24", pregunta))
    print("3) fusion RRF:", buscar(db, "demo24", pregunta))
    r = responder(db, "demo24", pregunta)
    print("4) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
