"""
servidor_mcp.py: el RAG de la fase 2 convertido en HERRAMIENTAS que un agente (Claude, un cliente MCP...) puede llamar.

Entra: peticiones MCP por stdin (JSON-RPC, una por linea); las manda un cliente MCP (Claude Desktop, el MCP Inspector, un script).
Sale: respuestas MCP por stdout. Por eso este archivo NUNCA hace print(): stdout es el canal del protocolo (los logs van a stderr).
Tres tools, que solo envuelven lo que ya existe (no hay logica de busqueda nueva):
    listar_fuentes()                                    -> que indices hay ahora mismo en index/ragpro.sqlite
    buscar_documentos(pregunta, fuente, n, top_k)       -> fase2/buscar_hibrido (vector + FTS5 + RRF): fragmentos con su puntuacion
    ampliar_contexto(chunk_id, modo, vecinos)           -> "ir a por mas": fragmentos vecinos o el documento entero
Problema que resuelve respecto a las fases 1-3: alli el PROGRAMA decide que buscar y pega el resultado en el prompt.
Aqui el MODELO decide: mira que hay (listar_fuentes), busca, y si no le basta pide mas (ampliar_contexto). Es el mismo RAG, como herramienta.
Ejemplo (desde la raiz):  .venv/bin/python fase4/servidor_mcp.py      (se queda esperando a un cliente; ver docs/15-mcp.md)
"""
import os
import re
import sys

# Un cliente MCP lanza este proceso desde donde quiera: comun.py lee .env, data/ e index/ con rutas relativas, asi que
# hay que situarse en la raiz del repo ANTES de importarlo (lo mismo que hace scripts/smoke.py)
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # un error "esperado": su mensaje le llega al modelo (cualquier otro se oculta)

import comun
from fase2.buscar_hibrido import fusionar_rrf
from fase2.buscar_lexico import buscar as buscar_palabras
from fase2.buscar_vector import buscar as buscar_vectores
from fase2.indexar import abrir_db, ficha_indice

mcp = MCPServer(
    "ragpro",
    instructions="Busca en los documentos indexados de la demo RAGPRO. Empieza con listar_fuentes, busca con buscar_documentos "
                 "y, si los fragmentos no bastan para contestar, usa ampliar_contexto antes de rendirte.")


def clave_de(fuente, n):
    # "demo" + 24 -> "demo24" (la misma regla que usa la pantalla). Si ese indice no existe, el error dice cuales hay.
    clave = comun.clave_indice(fuente, n)
    if ficha_indice(clave) is None:
        hay = [f["clave"] for f in leer_fichas()]
        raise ToolError("No hay indice '%s' (fuente=%s, n=%s). Indices disponibles: %s" % (clave, fuente, n, ", ".join(hay) or "ninguno"))
    return clave


def leer_fichas():
    # Las filas de indices_meta como lista de dicts (si la base aun no existe, lista vacia)
    if not os.path.exists(comun.DB_RUTA):
        return []
    db = abrir_db()
    try:
        cursor = db.execute("SELECT clave, fragmentos, modelo_emb, fecha FROM indices_meta ORDER BY clave")
        columnas = [c[0] for c in cursor.description]
        return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]
    finally:
        db.close()


@mcp.tool()
def listar_fuentes() -> list[dict]:
    """Lista las fuentes de documentos indexadas ahora mismo. Cada una trae los valores `fuente` y `n` que hay que pasar a
    buscar_documentos: demo (n = 24, 500 o 5000 documentos), demo2 y mios no usan n; ambos si."""
    fuentes = []
    for ficha in leer_fichas():
        partes = re.fullmatch(r"(demo|ambos)(\d+)", ficha["clave"]) if ficha["clave"] != "demo2" else None  # demo24 -> fuente "demo", n 24; demo2 no lleva n
        fuentes.append({"fuente": partes.group(1) if partes else ficha["clave"], "n": int(partes.group(2)) if partes else None,
                        "fragmentos": ficha["fragmentos"], "modelo_emb": ficha["modelo_emb"], "indexado": ficha["fecha"]})
    return fuentes


@mcp.tool()
def buscar_documentos(pregunta: str, fuente: str = "demo", n: int = 24, top_k: int = 4) -> list[dict]:
    """Busqueda hibrida (significado + palabras exactas, fusionadas con RRF) en una fuente indexada. Devuelve los `top_k`
    mejores fragmentos, el mejor primero. Cada uno trae su `chunk_id` (pasalo a ampliar_contexto si necesitas mas texto),
    el `doc_id` del documento, el texto y la `puntuacion` RRF (solo sirve para comparar entre si los resultados de esta llamada).
    `fuente`: demo, demo2, mios o ambos (mira listar_fuentes). `n` solo cuenta en demo y ambos."""
    clave = clave_de(fuente, n)
    aj = dict(comun.AJUSTES, top_k=top_k)
    db = abrir_db()
    try:
        try:
            # Exactamente lo que hace buscar_hibrido.buscar(), pero a la vista: se necesitan las dos listas para dar las posiciones
            por_vector = buscar_vectores(db, clave, pregunta, aj, aj["candidatos"])
            por_palabras = buscar_palabras(db, clave, pregunta, aj, aj["candidatos"])
        except OSError as error:  # URLError (Ollama apagado) es un OSError
            raise ToolError("No pude vectorizar la pregunta: ¿esta Ollama arrancado? (%s)" % error)
        resultados = []
        for puesto, rowid in enumerate(fusionar_rrf(por_vector, por_palabras, aj), start=1):
            doc_id, texto = db.execute("SELECT doc_id, texto FROM %s WHERE id = ?" % comun.tablas(clave)["chunks"], (rowid,)).fetchone()
            # La puntuacion RRF de este fragmento: la misma suma de fusionar_rrf (1 / (rrf + posicion)), una vez por lista donde sale
            puntuacion = sum(1 / (aj["rrf"] + lista.index(rowid) + 1) for lista in [por_vector, por_palabras] if rowid in lista)
            resultados.append({"puesto": puesto, "chunk_id": "%s:%d" % (clave, rowid), "doc_id": doc_id, "texto": texto,
                               "puntuacion": round(puntuacion, 5),
                               "posicion_en_vector": por_vector.index(rowid) + 1 if rowid in por_vector else None,
                               "posicion_en_palabras": por_palabras.index(rowid) + 1 if rowid in por_palabras else None})
        return resultados
    finally:
        db.close()


@mcp.tool()
def ampliar_contexto(chunk_id: str, modo: str = "vecinos", vecinos: int = 2) -> dict:
    """Pide MAS texto alrededor de un fragmento que ya devolvio buscar_documentos. `chunk_id` es el que venia en el resultado
    (por ejemplo "demo24:17"). `modo`: "vecinos" = `vecinos` fragmentos antes y despues, del mismo documento; "documento" = el
    documento entero. Usalo cuando el fragmento parece cortado o la respuesta puede estar justo antes o despues."""
    clave, _, rowid = chunk_id.rpartition(":")
    if not rowid.isdigit() or clave == "":
        raise ToolError("chunk_id no valido: %r (el formato es 'demo24:17', tal cual lo devuelve buscar_documentos)" % chunk_id)
    try:
        chunks = comun.tablas(clave)["chunks"]  # tablas() valida que la clave sea un nombre seguro para meterlo en el SQL
    except ValueError as error:
        raise ToolError(str(error))
    if ficha_indice(clave) is None:
        raise ToolError("No hay indice '%s'. Indices disponibles: %s" % (clave, ", ".join(f["clave"] for f in leer_fichas())))
    db = abrir_db()
    try:
        fila = db.execute("SELECT doc_id FROM %s WHERE id = ?" % chunks, (int(rowid),)).fetchone()
        if fila is None:
            raise ToolError("No existe el fragmento %s" % chunk_id)
        doc_id = fila[0]
        # Los fragmentos de un documento se guardaron seguidos (ids consecutivos), asi que "vecino" = id +/- 1 con el mismo doc_id
        todos = db.execute("SELECT id, texto FROM %s WHERE doc_id = ? ORDER BY id" % chunks, (doc_id,)).fetchall()
        if modo == "documento":
            elegidos = todos
        elif modo == "vecinos":
            elegidos = [f for f in todos if abs(f[0] - int(rowid)) <= max(0, min(vecinos, 10))]
        else:
            raise ToolError("modo no valido: %r (usa 'vecinos' o 'documento')" % modo)
        return {"doc_id": doc_id, "modo": modo, "fragmentos_del_documento": len(todos),
                "fragmentos": [{"chunk_id": "%s:%d" % (clave, f[0]), "texto": f[1]} for f in elegidos]}
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run("stdio")  # stdio: el cliente nos lanza como proceso hijo y habla por stdin/stdout. Sin red, sin OAuth.
