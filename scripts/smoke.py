"""
smoke.py: prueba rapida OFFLINE de las piezas que no dependen de red.

Entra: nada (no llama al LLM ni a Ollama; no toca index/ ni data/subidos/ (los indices de prueba van a una carpeta temporal)).
Sale: una linea OK o FALLO por comprobacion; termina con codigo 1 si alguna falla.
Incluye la fase 3 (RLM) con un LLM FALSO: el bucle, el hijo que ejecuta codigo y sus limites se prueban sin red.
Y la fase 4 (MCP): que el servidor importa y registra sus 3 tools.
Problema que resuelve: saber en 2 segundos si el codigo y el entorno estan sanos antes de
gastar tokens o esperar a Ollama. Es como un `npm test` minimo, sin framework: cada prueba
es una funcion que lanza AssertionError (assert) si algo no es lo esperado.
Ejemplo (desde la raiz):  .venv/bin/python scripts/smoke.py   (unos 5 s por los procesos hijo)
"""
import json
import os
import sqlite3
import sys
import tempfile
import time

# Este archivo vive en scripts/, asi que los imports (comun, fase1...) buscan en la raiz del repo
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)  # comun.py lee data/actividades.json con ruta relativa

import sqlite_vec

import comun
from fase1 import b_indice_local
from fase2 import buscar_hibrido, buscar_lexico
from fase2.indexar import abrir_db, ficha_indice, indexar, leer_fichas, trocear, vector_a_bytes
from fase3 import rlm


def prueba_corpus_demo():
    assert len(comun.cargar_corpus(24)) == 24
    assert len(comun.cargar_corpus(500)) == 500
    # Reproducible: la semilla fija (42) hace que el relleno sea siempre el mismo
    assert comun.cargar_corpus(500) == comun.cargar_corpus(500)
    # El corpus de 500 es el principio del de 5000
    assert comun.cargar_corpus(5000)[:500] == comun.cargar_corpus(500)


def prueba_corpus_demo2():
    corpus = comun.cargar_demo2()
    assert len(corpus) == 37
    ids = [d["id"] for d in corpus]
    for esperado in ["e08", "e09", "r01", "r04", "r05", "n06", "g01", "b01", "b02"]:  # los de las preguntas de prueba
        assert esperado in ids, esperado
    # Los temas que el relleno del corpus demo excluye solo pueden estar en los documentos de las preguntas
    prohibido = ["glute", "dolor", "recuper", "kettlebell", "burpee", "serrato", "goblet", "volumen", "descarga"]
    for doc in corpus:
        if doc["id"] not in ["e08", "e09", "r01", "r04", "r05", "n06"]:
            for palabra in prohibido:
                assert palabra not in doc["texto"].lower(), doc["id"] + " contiene " + palabra
    assert len(corpus[0]["texto"]) > 800  # documentos largos, no una frase


def prueba_corpus_subido():
    # Carpeta temporal: no toca tus documentos reales de data/subidos/
    carpeta = tempfile.mkdtemp()
    os.makedirs(carpeta + "/data/subidos")
    open(carpeta + "/data/subidos/vacaciones.txt", "w").write("Politica de vacaciones\nTienes 23 dias.\n")
    actual = os.getcwd()
    os.chdir(carpeta)
    try:
        corpus = comun.cargar_subidos()
    finally:
        os.chdir(actual)
    assert [d["id"] for d in corpus] == ["vacaciones"]
    assert corpus[0]["titulo"] == "Politica de vacaciones"


def prueba_trocear():
    doc = {"titulo": "Titulo", "texto": "Frase uno aqui. Frase dos aqui. Frase tres aqui. Frase cuatro aqui."}
    chico = dict(comun.AJUSTES, fragmento=30, solape=0)
    trozos = trocear(doc, chico)
    assert len(trozos) > 1, "con fragmento=30 debe salir mas de un trozo"
    assert all(t.startswith("Titulo. ") for t in trozos), "cada trozo repite el titulo"
    # Con solape, la ultima frase de un trozo se repite al principio del siguiente
    con_solape = trocear(doc, dict(chico, solape=40))
    assert "Frase dos aqui" in con_solape[0] and "Frase dos aqui" in con_solape[1]
    # Un fragmento grande deja el texto entero en un trozo
    assert len(trocear(doc, dict(comun.AJUSTES, fragmento=5000))) == 1


def prueba_indice_local():
    corpus = comun.cargar_corpus(24)
    indice = b_indice_local.construir_indice(corpus)
    assert "e08" in b_indice_local.buscar(indice, "que ejercicio trabaja el serrato?")
    # El indice a mano NO entiende sinonimos: "nalgas" no aparece en el texto
    assert indice.get("nalgas") is None
    assert b_indice_local.palabras("Glúteo, GLUTEO!") == ["gluteo", "gluteo"]


def prueba_rrf_a_mano():
    # La cuenta de docs/05: a=[10,20,30] y b=[30,10,40] con rrf=60
    # 10: 1/61 + 1/62 = 0.03252 | 30: 1/63 + 1/61 = 0.03175 | 20: 1/62 = 0.01613 | 40: 1/63 = 0.01587
    aj = dict(comun.AJUSTES, top_k=4, rrf=60)
    assert buscar_hibrido.fusionar_rrf([10, 20, 30], [30, 10, 40], aj) == [10, 30, 20, 40]
    # fusionar_rrf recorta a top_k
    assert buscar_hibrido.fusionar_rrf([10, 20, 30], [30, 10, 40], dict(aj, top_k=2)) == [10, 30]


def prueba_fts5_en_memoria():
    db = sqlite3.connect(":memory:")
    t = comun.tablas("t")  # las tablas de cada indice llevan el prefijo de su clave
    db.execute("CREATE TABLE %s (id INTEGER PRIMARY KEY, doc_id TEXT, texto TEXT)" % t["chunks"])
    db.execute("CREATE VIRTUAL TABLE %s USING fts5(texto, tokenize='unicode61 remove_diacritics 2')" % t["fts"])
    textos = ["El gluteo trabaja con hip thrust", "El serrato trabaja con press militar", "Dormir ayuda a recuperar",
              "Otro texto sobre gluteo y sentadilla", "Mas gluteo aqui", "Y mas gluteo alli"]
    for i, texto in enumerate(textos):
        db.execute("INSERT INTO %s VALUES (?, ?, ?)" % t["chunks"], (i + 1, "d%d" % i, texto))
        db.execute("INSERT INTO %s(rowid, texto) VALUES (?, ?)" % t["fts"], (i + 1, texto))
    assert buscar_lexico.buscar(db, "t", "que trabaja el glúteo?") != [], "sin tildes: 'glúteo' debe encontrar 'gluteo'"
    assert buscar_lexico.buscar(db, "t", "serrato?") == [2]
    # limite: por defecto top_k (4); el hibrido pide mas (candidatos)
    assert len(buscar_lexico.buscar(db, "t", "gluteo")) == 4
    assert len(buscar_lexico.buscar(db, "t", "gluteo", comun.AJUSTES, 20)) == 4  # solo hay 4 filas con "gluteo"
    assert len(buscar_lexico.buscar(db, "t", "gluteo", comun.AJUSTES, 2)) == 2


def prueba_claves_y_tablas():
    assert comun.clave_indice("demo", 24) == "demo24" and comun.clave_indice("demo2", 24) == "demo2"
    assert comun.clave_indice("mios", 500) == "mios" and comun.clave_indice("ambos", 500) == "ambos500"  # ambos depende de N
    assert comun.tablas("demo24") == {"chunks": "demo24_chunks", "vec": "demo24_vec", "fts": "demo24_fts"}
    for mala in ["", "Demo24", "a b", "x; DROP TABLE y", "../x", "1abc"]:
        try:
            comun.tablas(mala)
        except ValueError:
            continue
        raise AssertionError("clave no valida aceptada: " + repr(mala))


def prueba_indices_conviven():
    # Dos indices en UNA base: reindexar uno no toca al otro. Vectorizador falso (3 dimensiones): sin Ollama
    real = comun.vectorizar
    comun.vectorizar = lambda textos, aj=None: [[1.0, 0.0, 0.0]] * len(textos) if isinstance(textos, list) else [1.0, 0.0, 0.0]
    carpeta = tempfile.mkdtemp()
    ruta = carpeta + "/ragpro.sqlite"
    try:
        corpus = [{"id": "d1", "titulo": "Uno", "texto": "Hola mundo aqui."}, {"id": "d2", "titulo": "Dos", "texto": "Adios mundo aqui."}]
        assert indexar("demo24", corpus, comun.AJUSTES, None, "firma-a", ruta) == 2
        assert indexar("demo2", corpus[:1], comun.AJUSTES, None, None, ruta) == 1
        assert ficha_indice("demo24", ruta)["fragmentos"] == 2 and ficha_indice("demo24", ruta)["firma"] == "firma-a"
        assert ficha_indice("demo2", ruta)["fragmentos"] == 1 and ficha_indice("otro", ruta) is None
        antes = ficha_indice("demo24", ruta)["indexado_en"]
        assert indexar("demo2", corpus, comun.AJUSTES, None, None, ruta) == 2  # reindexar demo2...
        assert ficha_indice("demo24", ruta)["indexado_en"] == antes  # ...no toca demo24
        db = abrir_db(ruta)
        nombres = {f[0] for f in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for clave in ["demo24", "demo2"]:
            assert {clave + "_chunks", clave + "_vec", clave + "_fts"} <= nombres
        assert db.execute("SELECT count(*) FROM demo2_chunks").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM demo24_vec").fetchone()[0] == 2
        assert buscar_lexico.buscar(db, "demo24", "mundo") == [1, 2] or sorted(buscar_lexico.buscar(db, "demo24", "mundo")) == [1, 2]
        db.close()
    finally:
        comun.vectorizar = real


def prueba_sqlite_vec():
    db = sqlite3.connect(":memory:")
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.execute("CREATE VIRTUAL TABLE v USING vec0(embedding float[3])")
    db.execute("INSERT INTO v(rowid, embedding) VALUES (1, ?)", (vector_a_bytes([1, 0, 0]),))
    db.execute("INSERT INTO v(rowid, embedding) VALUES (2, ?)", (vector_a_bytes([0, 1, 0]),))
    filas = db.execute("SELECT rowid FROM v WHERE embedding MATCH ? AND k = 1 ORDER BY distance",
                       (vector_a_bytes([0.9, 0.1, 0]),)).fetchall()
    assert filas == [(1,)], "el vecino mas cercano de [0.9, 0.1, 0] es [1, 0, 0]"


def prueba_ajustes_por_defecto():
    assert comun.AJUSTES["top_k"] == 4 and comun.AJUSTES["candidatos"] == 20
    assert comun.AJUSTES["fragmento"] == 350 and comun.AJUSTES["rrf"] == 60


# ---------- Fase 3 (RLM) con un LLM falso: una funcion con la misma forma que comun.chatear_con_llm ----------
def llm_falso(respuestas):
    # Devuelve un "LLM" que contesta con la lista dada, en orden (la ultima se repite). Es como un mock de fetch en JS.
    llamadas = []

    def llm(mensajes, modelo, aj):
        llamadas.append(mensajes)
        texto = respuestas[min(len(llamadas) - 1, len(respuestas) - 1)]
        return {"texto": texto, "tokens_entrada": 100, "tokens_salida": 10, "ms": 1, "coste": 0.001}
    llm.llamadas = llamadas
    return llm


def prueba_rlm_parseo_bloques():
    texto = "Voy a mirar.\n```repl\nprint(len(contexto))\n```\ny luego\n```python\nprint(2)\n```\n```bash\nrm -rf /\n```"
    assert rlm.bloques_repl(texto) == ["print(len(contexto))", "print(2)"], "solo ```repl y ```python"
    assert rlm.bloques_repl("sin codigo") == []


def prueba_rlm_bucle_termina_con_final():
    llm = llm_falso(["```repl\nprint(len(contexto))\n```", '```repl\nfinal("e01 es la sentadilla [e01]")\n```'])
    r = rlm.responder("pregunta", comun.cargar_corpus(24), comun.AJUSTES, llm)
    assert r["texto"] == "e01 es la sentadilla [e01]" and r["iteraciones"] == 2 and r["topes"] == []
    assert r["tokens_entrada"] == 200 and r["traza"][0]["salida"].strip().isdigit()
    # El modelo raiz NO ve el corpus: ningun mensaje que le llega contiene texto de los documentos
    assert all("Sentadilla trasera" not in m["content"] for ms in llm.llamadas for m in ms), "el contexto se filtro al prompt"


def prueba_rlm_sin_bloque_se_avisa_una_vez():
    llm = llm_falso(["Creo que es e01, sin codigo", '```repl\nfinal("e01 [e01]")\n```'])
    r = rlm.responder("pregunta", comun.cargar_corpus(24), comun.AJUSTES, llm)
    assert r["iteraciones"] == 2 and r["texto"] == "e01 [e01]", "primero se le avisa, y despues acierta con un bloque"
    assert "No encontre ningun bloque" in llm.llamadas[1][-1]["content"]
    # Si repite sin codigo, su texto se toma como la respuesta
    r = rlm.responder("pregunta", comun.cargar_corpus(24), comun.AJUSTES, llm_falso(["sin codigo uno", "sin codigo dos"]))
    assert r["texto"] == "sin codigo dos" and r["iteraciones"] == 2


def prueba_rlm_tope_de_iteraciones():
    llm = llm_falso(["```repl\nprint('sigo explorando')\n```"] * 3 + ["Respuesta con lo que tengo [e01]"])
    r = rlm.responder("pregunta", comun.cargar_corpus(24), dict(comun.AJUSTES, rlm_iteraciones=3), llm)
    assert r["iteraciones"] == 3 and r["topes"] == ["iteraciones"] and r["forzada"], r["topes"]
    assert r["texto"] == "Respuesta con lo que tengo [e01]" and len(llm.llamadas) == 4  # 3 del bucle + 1 forzada


def prueba_rlm_tope_de_subllamadas():
    codigo = '```repl\nprint(llm_query("a")); print(llm_query("b")); print(llm_query("c"))\n```'
    llm = llm_falso([codigo, "Final forzado [e01]"])
    r = rlm.responder("pregunta", comun.cargar_corpus(24), dict(comun.AJUSTES, rlm_subllamadas=2), llm)
    assert r["subllamadas"] == 2 and "subllamadas" in r["topes"], r["topes"]
    assert "tope de sub-llamadas" in r["traza"][0]["salida"], "la tercera llm_query recibe un ERROR, no una respuesta"
    assert len(r["traza"][0]["subllamadas"]) == 2


def prueba_rlm_hijo_bloquea_open_import_eval():
    hijo = rlm.iniciar_hijo("contexto de prueba")
    try:
        sin_llm = lambda texto: ""
        for codigo, trozo in [("open('/etc/passwd')", "open"), ("import os", "import"), ("eval('1')", "eval"),
                              ("print(__import__('os'))", "__"), ("print((1).__class__)", "__"), ("exec('x=1')", "exec")]:
            res = rlm.ejecutar(hijo, codigo, 5, sin_llm)
            assert res["error"] != "" and trozo in res["error"], (codigo, res["error"])
        # Y el estado persiste entre ejecuciones (REPL persistente)
        rlm.ejecutar(hijo, "x = 41", 5, sin_llm)
        assert rlm.ejecutar(hijo, "print(x + 1)", 5, sin_llm)["salida"].strip() == "42"
    finally:
        rlm.cerrar_hijo(hijo)


def prueba_rlm_hijo_no_ve_la_api_key():
    clave = "OPENCODE_GO_API_KEY"
    anterior = os.environ.get(clave)
    os.environ[clave] = "clave-secreta-de-prueba"   # el PADRE la tiene...
    hijo = rlm.iniciar_hijo("x")
    try:
        entorno = hijo["listo"]["entorno"]            # ...pero el hijo informa de SUS variables de entorno
        assert clave not in entorno and all(not n.startswith("RAGPRO") for n in entorno), entorno
        assert len(entorno) <= 3, "el hijo deberia tener el entorno vacio (el sistema puede anadir 1 o 2): %s" % entorno
        # Y el codigo del modelo no tiene ni como mirar: no hay os ni import
        assert rlm.ejecutar(hijo, "print(os.environ)", 5, lambda t: "")["error"].startswith("NameError")
    finally:
        rlm.cerrar_hijo(hijo)
        if anterior is None:
            del os.environ[clave]
        else:
            os.environ[clave] = anterior


def prueba_rlm_timeout_mata_bucle_infinito():
    hijo = rlm.iniciar_hijo("x")
    try:
        inicio = time.time()
        res = rlm.ejecutar(hijo, "while True:\n    pass", 1, lambda t: "")
        assert "TimeoutError" in res["error"] and res["reiniciar"], res
        assert time.time() - inicio < 4, "el kill tiene que ser rapido"
        assert hijo["proceso"].poll() is not None, "el proceso hijo debe estar muerto"
    finally:
        rlm.cerrar_hijo(hijo)


# ---------- Fase 4 (servidor MCP): sin cliente ni Ollama, solo que el modulo importa y los tools estan registrados ----------
def prueba_mcp_tools_registrados():
    import asyncio
    from mcp.server.mcpserver.exceptions import ToolError
    from fase4 import servidor_mcp
    nombres = [t.name for t in asyncio.run(servidor_mcp.mcp.list_tools())]
    assert nombres == ["listar_fuentes", "buscar_documentos", "ampliar_contexto"], nombres
    # Los errores esperados salen como ToolError (su mensaje le llega al modelo) y antes de tocar Ollama
    for llamada in [lambda: servidor_mcp.ampliar_contexto("sin-dos-puntos"), lambda: servidor_mcp.ampliar_contexto("x; drop:1"),
                    lambda: servidor_mcp.buscar_documentos("hola", "fuente-que-no-existe", 24)]:
        try:
            llamada()
        except ToolError:
            continue
        raise AssertionError("deberia lanzar ToolError")


def con_mcp_de_pruebas(prueba):
    # Levanta scripts/mcp_pruebas.py (HTTP, sin auth) en un puerto libre, ejecuta prueba(url) y lo apaga. Sin red externa ni LLM.
    import socket
    import subprocess
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        puerto = sk.getsockname()[1]
    hijo = subprocess.Popen([sys.executable, "scripts/mcp_pruebas.py", str(puerto)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = "http://127.0.0.1:%d/mcp" % puerto
        for _ in range(50):  # espera a que escuche (hasta ~10 s)
            try:
                socket.create_connection(("127.0.0.1", puerto), 0.2).close()
                break
            except OSError:
                time.sleep(0.2)
        prueba(url)
    finally:
        hijo.terminate()
        hijo.wait(5)


def llm_falso_tools(guion):
    # Sustituye a comun.chatear_con_herramientas: devuelve los mensajes del guion uno a uno y apunta lo que recibio
    visto = []

    def falso(mensajes, modelo, herramientas, aj=comun.AJUSTES):
        visto.append({"mensajes": [dict(m) for m in mensajes], "herramientas": herramientas})
        return {"mensaje": guion.pop(0), "tokens_entrada": 10, "tokens_salida": 5, "ms": 1, "coste": 0.0}
    return falso, visto


def llamada(nombre, args, i="c1"):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": i, "type": "function", "function": {"name": nombre, "arguments": args}}]}


def prueba_mcp_cliente_lista_y_llama():
    from fase5 import cliente_mcp

    def prueba(url):
        r = cliente_mcp.listar_tools(url)  # sin token: el MCP de pruebas no tiene auth
        tools = {t["name"]: t for t in r["tools"]}
        assert set(tools) == {"ocupacion_actual", "listar_reservas", "reservar_sala"}, tools.keys()
        assert tools["ocupacion_actual"]["readOnly"] and not tools["reservar_sala"]["readOnly"]  # la que escribe se marca como tal
        falso, visto = llm_falso_tools([llamada("ocupacion_actual", '{"sala": "yoga"}'), {"role": "assistant", "content": "Hay 6 [mcp:ocupacion_actual]"}])
        original, comun.chatear_con_herramientas = comun.chatear_con_herramientas, falso
        try:
            res = cliente_mcp.responder("cuanta gente hay en yoga?", [{"id": "b01", "texto": "aforo 18"}], url, "", ["ocupacion_actual"], "Es un gimnasio", comun.AJUSTES)
        finally:
            comun.chatear_con_herramientas = original
        assert res["texto"] == "Hay 6 [mcp:ocupacion_actual]" and res["mcp_error"] == ""
        assert res["llamadas_mcp"][0]["tool"] == "ocupacion_actual" and '"personas": 6' in res["llamadas_mcp"][0]["resultado"]
        assert [h["function"]["name"] for h in visto[0]["herramientas"]] == ["ocupacion_actual"]  # solo la autorizada se ofrece al modelo
        sistema = visto[0]["mensajes"][0]["content"]
        assert "Es un gimnasio" in sistema and "[b01]" in visto[0]["mensajes"][1]["content"]  # instrucciones del usuario + contexto RAG
        assert res["tokens_entrada"] == 20  # se suman las dos vueltas

    con_mcp_de_pruebas(prueba)


def prueba_mcp_no_ejecuta_tools_no_autorizadas():
    from fase5 import cliente_mcp

    def prueba(url):
        # El modelo "alucina" una tool que existe en el MCP pero NO esta autorizada: debe rechazarse sin llegar a ejecutarse
        falso, _ = llm_falso_tools([llamada("reservar_sala", '{"sala": "yoga", "hora": "18:00", "nombre": "x"}'), {"role": "assistant", "content": "no pude"}])
        original, comun.chatear_con_herramientas = comun.chatear_con_herramientas, falso
        try:
            res = cliente_mcp.responder("reserva yoga", [], url, "", ["ocupacion_actual"], "", comun.AJUSTES)
        finally:
            comun.chatear_con_herramientas = original
        assert "no autorizada" in res["llamadas_mcp"][0]["error"], res["llamadas_mcp"]
        assert asyncio_reservas(url) == []  # y el MCP no registro ninguna reserva

    def asyncio_reservas(url):
        import asyncio

        async def pedir():
            async with cliente_mcp.abrir(url, "", 10) as (sesion, _):
                return (await sesion.call_tool("listar_reservas", {"sala": "yoga"})).content
        return asyncio.run(pedir())

    con_mcp_de_pruebas(prueba)


def prueba_mcp_caido_degrada_a_solo_rag():
    from fase5 import cliente_mcp
    falso, visto = llm_falso_tools([{"role": "assistant", "content": "segun el documento [b01]"}])
    original, comun.chatear_con_herramientas = comun.chatear_con_herramientas, falso
    try:
        res = cliente_mcp.responder("aforo?", [{"id": "b01", "texto": "18"}], "http://127.0.0.1:9/mcp", "", ["x"], "", comun.AJUSTES)  # puerto 9: nadie escucha
    finally:
        comun.chatear_con_herramientas = original
    assert res["mcp_error"] != "" and res["llamadas_mcp"] == [] and "[b01]" in res["texto"]
    assert visto[0]["herramientas"] is None  # sin MCP: el modelo no ve ninguna tool
    for url in ["file:///etc/passwd", "ftp://x/mcp", "", "http://"]:
        try:
            cliente_mcp.validar_url(url)
        except ValueError:
            continue
        raise AssertionError("deberia rechazar " + repr(url))


def prueba_mcp_prompt_y_encadenado():
    from fase5 import cliente_mcp
    tools = [{"name": "t"}]
    sin_rag = cliente_mcp.preparar("hola", [], "", tools, "NUNCA pidas ids")[0]["content"]
    assert "documentos" not in sin_rag and "NUNCA pidas ids" in sin_rag  # sin RAG no se habla de documentos; las instrucciones del servidor entran
    assert "NO ENCONTRADO" not in sin_rag and "EXPLORA" in sin_rag
    assert "instrucciones" not in cliente_mcp.preparar("hola", [], "", tools, "")[0]["content"].lower().split("explora")[0]
    msgs = cliente_mcp.preparar("hola", [{"id": "b01", "texto": "x"}], "mis reglas", tools)
    assert "[b01]" in msgs[1]["content"] and "mis reglas" in msgs[0]["content"]
    assert "Contexto" not in cliente_mcp.preparar("hola", [], "", tools)[1]["content"]  # RAG desmarcado: el usuario solo lleva la pregunta

    def prueba(url):
        # El modelo encadena TRES vueltas de tools antes de contestar: el bucle no se corta en la primera
        falso, visto = llm_falso_tools([llamada("listar_reservas", '{"sala": "yoga"}', "a"), llamada("ocupacion_actual", '{"sala": "yoga"}', "b"),
                                        llamada("listar_reservas", '{"sala": "cardio"}', "c"), {"role": "assistant", "content": "listo"}])
        original, comun.chatear_con_herramientas = comun.chatear_con_herramientas, falso
        try:
            res = cliente_mcp.responder("x", [], url, "", ["listar_reservas", "ocupacion_actual"], "", comun.AJUSTES, True)
        finally:
            comun.chatear_con_herramientas = original
        assert [l["vuelta"] for l in res["llamadas_mcp"]] == [1, 2, 3] and res["texto"] == "listo"
        assert res["enviado"]["instrucciones_servidor"] is True and "Estado en vivo del gimnasio" in res["enviado"]["sistema"]  # lo declarado por el MCP llega al prompt

    con_mcp_de_pruebas(prueba)


def prueba_leer_fichas_y_comparativa():
    # /api/indices = leer_fichas(): todas las filas de indices_meta (lista vacia si no hay base). Vectorizador falso: sin Ollama
    real = comun.vectorizar
    comun.vectorizar = lambda textos, aj=None: [[1.0, 0.0, 0.0]] * len(textos) if isinstance(textos, list) else [1.0, 0.0, 0.0]
    carpeta = tempfile.mkdtemp()
    ruta = carpeta + "/ragpro.sqlite"
    try:
        assert leer_fichas(ruta) == [] and not os.path.exists(ruta)  # sin base: lista vacia y no la crea
        corpus = [{"id": "d1", "titulo": "Uno", "texto": "Hola mundo aqui."}]
        indexar("demo24", corpus, comun.AJUSTES, None, None, ruta)
        indexar("demo2", corpus, comun.AJUSTES, None, None, ruta)
        fichas = leer_fichas(ruta)
        assert [f["clave"] for f in fichas] == ["demo2", "demo24"], fichas  # ordenadas por clave
        assert {"fragmentos", "modelo_emb", "dimension", "segundos", "fecha", "indexado_en", "hnsw_de"} <= set(fichas[0])
        # /api/comparativa lee runs/comparar_<corpus>.json y devuelve None si comparar.py aun no lo ha escrito
        import servidor
        assert set(servidor.comparativa()) == {"demo", "demo2"}
    finally:
        comun.vectorizar = real


PRUEBAS = [prueba_corpus_demo, prueba_corpus_demo2, prueba_corpus_subido, prueba_trocear, prueba_indice_local, prueba_rrf_a_mano,
           prueba_fts5_en_memoria, prueba_claves_y_tablas, prueba_indices_conviven, prueba_leer_fichas_y_comparativa, prueba_sqlite_vec, prueba_ajustes_por_defecto,
           prueba_rlm_parseo_bloques, prueba_rlm_bucle_termina_con_final, prueba_rlm_sin_bloque_se_avisa_una_vez, prueba_rlm_tope_de_iteraciones,
           prueba_rlm_tope_de_subllamadas, prueba_rlm_hijo_bloquea_open_import_eval, prueba_rlm_hijo_no_ve_la_api_key,
           prueba_rlm_timeout_mata_bucle_infinito, prueba_mcp_tools_registrados,
           prueba_mcp_cliente_lista_y_llama, prueba_mcp_no_ejecuta_tools_no_autorizadas, prueba_mcp_caido_degrada_a_solo_rag, prueba_mcp_prompt_y_encadenado]

fallos = 0
for prueba in PRUEBAS:
    try:
        prueba()
        print("OK    ", prueba.__name__)
    except Exception as error:  # AssertionError u otro: se cuenta como fallo y se sigue
        fallos += 1
        print("FALLO ", prueba.__name__, "->", repr(error))
print("%d/%d comprobaciones OK" % (len(PRUEBAS) - fallos, len(PRUEBAS)))
sys.exit(1 if fallos else 0)
