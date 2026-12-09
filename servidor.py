"""
servidor.py: el backend del frontal. Un http.server de la libreria estandar (como un Express minimo).

Entra: peticiones HTTP del navegador (JSON). Sale: JSON, y la pagina web/index.html.
Rutas:  GET /  /api/estado  /api/progreso  /api/indices  /api/comparativa   |   POST /api/preguntar  /api/rlm  /api/vector_hnsw  /api/ajustes
        /api/subir  /api/borrar  /api/indexar  /api/mcp/tools  /api/mcp/preguntar
Por defecto solo escucha en 127.0.0.1 (nadie de fuera puede llamarlo). Con RAGPRO_HOST=0.0.0.0 escucha en toda la red local (para abrirlo desde el movil):
OJO, la API no tiene login y gasta tus tokens, asi que solo en una red de confianza. No reutiliza logica: importa
responder() de cada script de fase1/ y fase2/. La API key vive en comun.py y nunca sale de aqui.
Ejemplo (desde la raiz):  python servidor.py   y abre http://127.0.0.1:8765
"""
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import comun
from fase1 import a_todo_en_el_prompt, b_indice_local
from fase2 import buscar_hibrido, buscar_lexico, buscar_vector, buscar_vector_hnsw, simulacion_hnsw
from fase2.indexar import abrir_db, ficha_indice, indexar, leer_fichas, trocear
from fase3 import rlm
from fase5 import cliente_mcp

HOST = os.environ.get("RAGPRO_HOST", "127.0.0.1")  # "0.0.0.0" = visible desde otros dispositivos de la red (movil)
PUERTO = int(os.environ.get("RAGPRO_PUERTO", "8765"))  # si el 8765 esta ocupado: RAGPRO_PUERTO=8766
MAX_ARCHIVO = 2 * 1024 * 1024  # 2 MB por documento
NOMBRE_VALIDO = r"[\w\- ]+\.(txt|md)"  # sin "/" ni "..": solo un nombre de archivo

# Estado en memoria del proceso (como variables de modulo en Node)
progreso = {"activo": False, "hechos": 0, "total": 0, "error": ""}
cache_1b = {}  # el indice local (dict) de la fase 1B, por fuente: se reconstruye si cambian los docs


def leer_json(ruta, defecto):
    return json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else defecto


def leer_ajustes():
    aj = dict(comun.AJUSTES)
    aj.update(leer_json("ajustes.json", {}))
    return aj


def guardar_ajustes(datos):
    aj = leer_ajustes()
    for clave in comun.AJUSTES:  # solo claves conocidas, y del mismo tipo que el valor por defecto
        if clave in datos:
            aj[clave] = type(comun.AJUSTES[clave])(datos[clave])
    for clave in ["top_k", "candidatos", "fragmento", "ventana", "rrf"]:
        if aj[clave] < 1:
            raise ValueError(clave + " debe ser >= 1")
    json.dump(aj, open("ajustes.json", "w", encoding="utf-8"), indent=2)
    return aj


def archivos_subidos():
    return sorted(os.listdir("data/subidos")) if os.path.isdir("data/subidos") else []


def firma(fuente, n):
    # "Huella" del corpus: si cambia (otro N, otro documento subido), el indice esta desactualizado
    mios = ",".join(a + ":" + str(os.path.getsize("data/subidos/" + a)) for a in archivos_subidos())
    demo2 = ",".join(a + ":" + str(os.path.getsize("data/demo2/" + a)) for a in sorted(os.listdir("data/demo2")))
    return {"demo": "demo:%d" % n, "demo2": "demo2:" + demo2, "mios": "mios:" + mios, "ambos": "demo:%d+mios:%s" % (n, mios)}[fuente]


def corpus_de(fuente, n):
    if fuente == "demo":
        return comun.cargar_corpus(n)
    if fuente == "demo2":  # corpus fijo: el N no cuenta
        return comun.cargar_demo2()
    if fuente == "mios":
        return comun.cargar_subidos()
    return comun.cargar_corpus(n) + comun.cargar_subidos()


def estado_indice(fuente, n, aj):
    ficha = ficha_indice(comun.clave_indice(fuente, n))
    if ficha is None:
        return {"existe": False}
    # Un indice creado sin firma (por ejemplo desde comparar.py) se da por al dia en cuanto a documentos
    ficha["firma"] = ficha["firma"] or firma(fuente, n)
    cambio = ficha["firma"] != firma(fuente, n) or any(ficha[c] != aj[c] for c in ["fragmento", "solape", "modelo_emb"])
    ficha.update({"existe": True, "desactualizado": cambio})
    return ficha


def trabajo_indexar(fuente, n, aj):
    # Corre en un hilo aparte: la UI pregunta /api/progreso mientras tanto
    progreso.update({"activo": True, "hechos": 0, "total": 0, "error": ""})
    try:
        corpus = corpus_de(fuente, n)
        clave = comun.clave_indice(fuente, n)
        total = indexar(clave, corpus, aj, lambda hechos, total: progreso.update({"hechos": hechos, "total": total}), firma(fuente, n))
        cache_1b[(fuente, n)] = (firma(fuente, n), b_indice_local.construir_indice(corpus))  # fase 1B
        print("indexado", clave, total, "fragmentos")
    except Exception as error:
        progreso["error"] = str(error)
    progreso["activo"] = False


def preguntar(datos):
    aj = leer_ajustes()
    fuente, n, enfoque, pregunta = datos["fuente"], int(datos["n"]), datos["enfoque"], datos["pregunta"]
    corpus = corpus_de(fuente, n)
    if corpus == []:
        return {"error": "No hay documentos subidos."}
    if enfoque == "1a":
        return a_todo_en_el_prompt.responder(pregunta, corpus, aj)
    if enfoque == "1b":
        if cache_1b.get((fuente, n), ("", 0))[0] != firma(fuente, n):
            cache_1b[(fuente, n)] = (firma(fuente, n), b_indice_local.construir_indice(corpus))
        return b_indice_local.responder(pregunta, corpus, cache_1b[(fuente, n)][1], aj)
    clave = comun.clave_indice(fuente, n)
    if ficha_indice(clave) is None:
        return {"error": "sin_indice"}
    db = abrir_db()  # una conexion por peticion: sqlite no las comparte entre hilos
    try:
        tabla_chunks = comun.tablas(clave)["chunks"]
        modulo = {"vector": buscar_vector, "lexico": buscar_lexico, "hibrido": buscar_hibrido}[enfoque]
        r = modulo.responder(db, clave, pregunta, aj)
        for nombre in r["listas"]:  # rowid de fragmento -> {id de documento, rowid}, para mostrarlo
            r["listas"][nombre] = [{"id": db.execute("SELECT doc_id FROM %s WHERE id = ?" % tabla_chunks, (i,)).fetchone()[0],
                                    "rowid": i} for i in r["listas"][nombre]]
        return r
    finally:
        db.close()


def vector_hnsw(datos):
    # Solo la busqueda vectorial, dos veces (fuerza bruta y HNSW) con el mismo vector: sin LLM, para comparar ms y top-k
    fuente, n = datos["fuente"], int(datos["n"])
    clave = comun.clave_indice(fuente, n)
    if ficha_indice(clave) is None:
        return {"error": "sin_indice"}
    ef = int(datos.get("ef_search", buscar_vector_hnsw.EF_SEARCH))  # viaja en la peticion; no se guarda en ajustes.json
    if not 1 <= ef <= 2000:
        raise ValueError("ef_search debe estar entre 1 y 2000")
    r = buscar_vector_hnsw.comparar(clave, datos["pregunta"], leer_ajustes(), ef)
    db = abrir_db()
    try:
        for tipo in ["fuerza_bruta", "hnsw"]:  # rowid de fragmento -> id de documento, para mostrarlo
            r[tipo]["docs"] = [db.execute("SELECT doc_id FROM %s WHERE id = ?" % comun.tablas(clave)["chunks"], (i,)).fetchone()[0] for i in r[tipo]["ids"]]
    finally:
        db.close()
    return r


def hnsw_simulacion(datos):
    # La SIMULACION didactica (fase2/simulacion_hnsw.py): siempre sobre el corpus Demo N=24, para que sea instantanea
    clave = comun.clave_indice("demo", 24)
    if ficha_indice(clave) is None:
        return {"error": "Falta el indice del corpus Demo N=24: indexalo para ver la simulacion."}
    M, efc, efs = int(datos["M"]), int(datos["ef_construction"]), int(datos["ef_search"])
    if not (2 <= M <= 64 and 1 <= efc <= 500 and 1 <= efs <= 500):
        raise ValueError("M entre 2 y 64; ef_construction y ef_search entre 1 y 500")
    return simulacion_hnsw.simular(clave, datos["pregunta"], M, efc, efs, leer_ajustes())


def preguntar_rlm(datos):
    # Fase 3 (RLM): ruta aparte porque es lenta (varias llamadas encadenadas al LLM) y la pantalla la lanza solo si se pide
    corpus = corpus_de(datos["fuente"], int(datos["n"]))
    if corpus == []:
        return {"error": "No hay documentos subidos."}
    return rlm.responder(datos["pregunta"], corpus, leer_ajustes())


def mcp_tools(datos):
    # Demo 3: "Conectar". Abre una sesion MCP efimera, pide tools/list y la cierra. El token (opcional) no se guarda en ningun sitio.
    return cliente_mcp.listar_tools(datos["url"], datos.get("token", ""), leer_ajustes())


def fragmentos_hibrido(fuente, n, pregunta, aj):
    # El contexto "fijo" de la demo 3: los fragmentos que recupera el hibrido de la fase 2 (sin llamar al LLM)
    clave = comun.clave_indice(fuente, n)
    if ficha_indice(clave) is None:
        return None
    db = abrir_db()
    try:
        ids = buscar_hibrido.buscar(db, clave, pregunta, aj)
        return [{"id": f[0], "rowid": i, "texto": f[1]} for i in ids
                for f in [db.execute("SELECT doc_id, texto FROM %s WHERE id = ?" % comun.tablas(clave)["chunks"], (i,)).fetchone()]]
    finally:
        db.close()


def preguntar_mcp(datos):
    # Demo 3: RAG hibrido (documentos fijos) + tools del MCP que el usuario autorizo (contexto dinamico), en una sola respuesta
    aj = leer_ajustes()
    fragmentos, aviso_rag = [], ""
    if datos.get("usar_rag", True):
        fragmentos = fragmentos_hibrido(datos["fuente"], int(datos["n"]), datos["pregunta"], aj)
        if fragmentos is None:
            fragmentos, aviso_rag = [], "No hay indice para este corpus: se contesta sin documentos (indexa el corpus para usar el RAG)."
    r = cliente_mcp.responder(datos["pregunta"], fragmentos, datos.get("url", ""), datos.get("token", ""),
                              datos.get("tools_autorizadas", []), datos.get("instrucciones", ""), aj, bool(datos.get("usar_instr_servidor", False)))
    r["fragmentos"], r["aviso_rag"] = fragmentos, aviso_rag
    return r


def estado(consulta):
    aj = leer_ajustes()
    fuente, n = consulta.get("fuente", ["demo"])[0], int(consulta.get("n", ["24"])[0])
    docs = []
    for doc in comun.cargar_subidos():
        docs.append({"id": doc["id"], "fragmentos": len(trocear(doc, aj))})
    return {"ajustes": aj, "defecto": comun.AJUSTES, "indice": estado_indice(fuente, n, aj),
            "docs": docs, "archivos": archivos_subidos()}


def comparativa():
    # Lo que dejo comparar.py en runs/ (None si nadie lo ha ejecutado aun): la pantalla lo marca como "medicion offline", no como respuesta a tu pregunta
    return {c: leer_json("runs/comparar_%s.json" % c, None) for c in ["demo", "demo2"]}


def subir(datos):
    nombre, texto = datos["nombre"], datos["texto"]
    if not re.fullmatch(NOMBRE_VALIDO, nombre) or nombre.startswith("."):
        raise ValueError("nombre no valido (solo .txt o .md, sin rutas): " + nombre)
    if len(texto.encode()) > MAX_ARCHIVO:
        raise ValueError(nombre + ": mas de 2 MB")
    os.makedirs("data/subidos", exist_ok=True)
    open("data/subidos/" + nombre, "w", encoding="utf-8").write(texto)
    return {"ok": True}


def borrar(datos):
    if not re.fullmatch(NOMBRE_VALIDO, datos["nombre"]) or not os.path.exists("data/subidos/" + datos["nombre"]):
        raise ValueError("no existe: " + datos["nombre"])
    os.remove("data/subidos/" + datos["nombre"])
    return {"ok": True}


def indexar_ahora(datos):
    if progreso["activo"]:
        raise ValueError("ya hay una indexacion en curso")
    threading.Thread(target=trabajo_indexar, args=(datos["fuente"], int(datos["n"]), leer_ajustes())).start()
    return {"ok": True}


RUTAS_POST = {"/api/preguntar": preguntar, "/api/rlm": preguntar_rlm, "/api/vector_hnsw": vector_hnsw, "/api/hnsw_simulacion": hnsw_simulacion, "/api/ajustes": guardar_ajustes, "/api/subir": subir,
              "/api/borrar": borrar, "/api/indexar": indexar_ahora,
              "/api/mcp/tools": mcp_tools, "/api/mcp/preguntar": preguntar_mcp}


class Manejador(BaseHTTPRequestHandler):
    def enviar(self, codigo, dato, tipo="application/json"):
        cuerpo = dato if isinstance(dato, bytes) else json.dumps(dato).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def origen_valido(self):
        # Sin esto, cualquier web que tengas abierta podria llamar a localhost desde tu navegador
        propios = ["127.0.0.1:%d" % PUERTO, "localhost:%d" % PUERTO]
        origen = self.headers.get("Origin", "http://127.0.0.1:%d" % PUERTO)
        if HOST != "127.0.0.1":  # modo red local: tambien vale la IP de esta maquina (una IP literal no sirve para el ataque de DNS rebinding; un nombre ajeno, si)
            es_ip = lambda h: re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:%d" % PUERTO, h or "") is not None
            return (self.headers.get("Host") in propios or es_ip(self.headers.get("Host"))) and (origen.split("//")[1] in propios or es_ip(origen.split("//")[1]))
        return self.headers.get("Host") in propios and origen.split("//")[1] in propios

    def do_GET(self):
        url = urlparse(self.path)
        if not self.origen_valido():
            self.enviar(403, {"error": "origen no permitido"})
        elif url.path == "/":
            self.enviar(200, open("web/index.html", "rb").read(), "text/html")
        elif url.path == "/api/estado":
            self.enviar(200, estado(parse_qs(url.query)))
        elif url.path == "/api/progreso":
            self.enviar(200, progreso)
        elif url.path == "/api/indices":
            self.enviar(200, {"indices": leer_fichas()})
        elif url.path == "/api/comparativa":
            self.enviar(200, comparativa())
        else:
            self.enviar(404, {"error": "no existe"})

    def do_POST(self):
        if not self.origen_valido() or self.path not in RUTAS_POST:
            return self.enviar(403, {"error": "no permitido"})
        try:
            largo = int(self.headers.get("Content-Length", 0))
            if largo > MAX_ARCHIVO * 2:
                raise ValueError("peticion demasiado grande")
            self.enviar(200, RUTAS_POST[self.path](json.loads(self.rfile.read(largo))))
        except Exception as error:  # el mensaje no lleva la key: viene de urllib o de ValueError
            self.enviar(400, {"error": str(error)})


if __name__ == "__main__":
    print("1) servidor en http://%s:%d (%s). Ctrl+C para parar" % (HOST, PUERTO, "solo local" if HOST == "127.0.0.1" else "visible en la red local: sin login"))
    ThreadingHTTPServer((HOST, PUERTO), Manejador).serve_forever()
