"""
smoke.py: prueba rapida OFFLINE de las piezas que no dependen de red.

Entra: nada (no llama al LLM ni a Ollama; no toca index/ ni data/subidos/).
Sale: una linea OK o FALLO por comprobacion; termina con codigo 1 si alguna falla.
Problema que resuelve: saber en 2 segundos si el codigo y el entorno estan sanos antes de
gastar tokens o esperar a Ollama. Es como un `npm test` minimo, sin framework: cada prueba
es una funcion que lanza AssertionError (assert) si algo no es lo esperado.
Ejemplo (desde la raiz):  .venv/bin/python scripts/smoke.py
"""
import os
import sqlite3
import sys
import tempfile

# Este archivo vive en scripts/, asi que los imports (comun, fase1...) buscan en la raiz del repo
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)  # comun.py lee data/actividades.json con ruta relativa

import sqlite_vec

import comun
from fase1 import b_indice_local
from fase2 import buscar_hibrido, buscar_lexico
from fase2.indexar import trocear, vector_a_bytes


def prueba_corpus_demo():
    assert len(comun.cargar_corpus(24)) == 24
    assert len(comun.cargar_corpus(500)) == 500
    # Reproducible: la semilla fija (42) hace que el relleno sea siempre el mismo
    assert comun.cargar_corpus(500) == comun.cargar_corpus(500)
    # El corpus de 500 es el principio del de 5000
    assert comun.cargar_corpus(5000)[:500] == comun.cargar_corpus(500)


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
    db.execute("CREATE TABLE chunks (id INTEGER PRIMARY KEY, doc_id TEXT, texto TEXT)")
    db.execute("CREATE VIRTUAL TABLE fts_chunks USING fts5(texto, tokenize='unicode61 remove_diacritics 2')")
    textos = ["El gluteo trabaja con hip thrust", "El serrato trabaja con press militar", "Dormir ayuda a recuperar",
              "Otro texto sobre gluteo y sentadilla", "Mas gluteo aqui", "Y mas gluteo alli"]
    for i, texto in enumerate(textos):
        db.execute("INSERT INTO chunks VALUES (?, ?, ?)", (i + 1, "d%d" % i, texto))
        db.execute("INSERT INTO fts_chunks(rowid, texto) VALUES (?, ?)", (i + 1, texto))
    assert buscar_lexico.buscar(db, "que trabaja el glúteo?") != [], "sin tildes: 'glúteo' debe encontrar 'gluteo'"
    assert buscar_lexico.buscar(db, "serrato?") == [2]
    # limite: por defecto top_k (4); el hibrido pide mas (candidatos)
    assert len(buscar_lexico.buscar(db, "gluteo")) == 4
    assert len(buscar_lexico.buscar(db, "gluteo", comun.AJUSTES, 20)) == 4  # solo hay 4 filas con "gluteo"
    assert len(buscar_lexico.buscar(db, "gluteo", comun.AJUSTES, 2)) == 2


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


PRUEBAS = [prueba_corpus_demo, prueba_corpus_subido, prueba_trocear, prueba_indice_local, prueba_rrf_a_mano,
           prueba_fts5_en_memoria, prueba_sqlite_vec, prueba_ajustes_por_defecto]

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
