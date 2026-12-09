"""
simulacion_hnsw.py: una SIMULACION EDUCATIVA de HNSW, escrita a mano. NO es el motor que responde preguntas.

Por que existe: vectorlite/hnswlib (el motor REAL de buscar_vector_hnsw.py) no expone el camino que recorre una consulta (se
comprobo: la extension solo ofrece knn_search, knn_param, vector_distance, vector_to_json y vector_from_json; ni contadores
ni modo debug). Para poder VER las capas, los saltos y como M / ef_construction / ef_search cambian el recorrido, este archivo
implementa el algoritmo de HNSW en Python puro (~100 lineas) y registra cada paso.
Entra: los vectores del indice demo24 (index/ragpro.sqlite) (los mismos que el motor real), una pregunta y M, ef_construction, ef_search.
Sale: el grafo (capas y aristas), el camino capa por capa, los nodos visitados y el top-k, comparado con el exacto.
OJO: es ilustrativa. Con 37 vectores la diferencia es minima y el grafo no es identico al de hnswlib (otros desempates, otro
azar); explica el ALGORITMO, no reproduce bit a bit al motor real. La API lo marca siempre como "simulacion".
Ejemplo (desde la raiz):  python -m fase2.simulacion_hnsw "que levantamiento con barra sirve para desarrollar las nalgas?"
"""
import math
import random
import struct
import sys

import comun
from fase2 import buscar_vector_hnsw
from fase2.indexar import abrir_db


def distancia(a, b):
    # Distancia coseno entre vectores ya normalizados: 1 - producto escalar
    return 1 - sum(x * y for x, y in zip(a, b))


def buscar_en_capa(grafo, consulta, entradas, ef, capa, traza=None):
    # Busqueda "voraz" dentro de UNA capa: parte de los nodos de entrada, mira los vecinos del mas cercano pendiente, y
    # para cuando ya no puede mejorar a los ef mejores que lleva. Con ef=1 es el salto simple de las capas altas.
    vectores, enlaces = grafo["vectores"], grafo["enlaces"][capa]
    d = {n: distancia(vectores[n], consulta) for n in entradas}
    visitados = set(entradas)
    candidatos = sorted(entradas, key=lambda n: d[n])  # por explorar, el mas cercano primero
    resultados = sorted(entradas, key=lambda n: d[n])  # los mejores hasta ahora (max ef)
    while candidatos:
        actual = candidatos.pop(0)
        if len(resultados) >= ef and d[actual] > d[resultados[-1]]:
            break  # el mejor pendiente ya es peor que todos los guardados: no hay nada que mejorar
        nuevos = [v for v in enlaces.get(actual, []) if v not in visitados]
        for v in nuevos:
            visitados.add(v)
            d[v] = distancia(vectores[v], consulta)
            if len(resultados) < ef or d[v] < d[resultados[-1]]:
                candidatos.append(v)
                resultados.append(v)
                resultados.sort(key=lambda n: d[n])
                resultados = resultados[:ef]
        candidatos.sort(key=lambda n: d[n])
        if traza is not None:
            traza.append({"actual": actual, "vecinos": [{"id": v, "dist": round(d[v], 4), "entra": v in resultados} for v in nuevos]})
    if traza is not None:
        traza.append({"visitados": len(visitados)})
    return resultados, d, visitados


def construir(vectores, M, ef_construction, semilla=42):
    # vectores: {id: vector}. Cada nodo recibe una capa maxima al azar (casi todos 0; pocos suben): asi las capas
    # altas tienen pocos nodos. Se inserta de uno en uno, conectandolo a sus M vecinos mas cercanos en cada capa.
    azar = random.Random(semilla)
    nivel_medio = 1 / math.log(max(M, 2))
    grafo = {"vectores": vectores, "enlaces": [], "niveles": {}, "entrada": None, "M": M}
    for nodo in vectores:
        nivel = int(-math.log(1 - azar.random()) * nivel_medio)
        grafo["niveles"][nodo] = nivel
        while len(grafo["enlaces"]) <= nivel:
            grafo["enlaces"].append({})
        if grafo["entrada"] is None:
            grafo["entrada"] = nodo
            continue
        puntos = [grafo["entrada"]]
        tope = grafo["niveles"][grafo["entrada"]]
        for capa in range(tope, nivel, -1):  # bajar hasta la capa del nodo nuevo, sin conectar
            puntos = buscar_en_capa(grafo, vectores[nodo], puntos, 1, capa)[0]
        for capa in range(min(nivel, tope), -1, -1):  # desde ahi hacia abajo: buscar vecinos y conectar
            cercanos = buscar_en_capa(grafo, vectores[nodo], puntos, ef_construction, capa)[0]
            maximo = 2 * M if capa == 0 else M  # la capa 0 admite el doble de enlaces (como hnswlib)
            grafo["enlaces"][capa][nodo] = cercanos[:M]
            for v in cercanos[:M]:
                lista = grafo["enlaces"][capa].setdefault(v, [])
                lista.append(nodo)
                if len(lista) > maximo:  # se pasa: se queda con los mas cercanos a si mismo
                    lista.sort(key=lambda n: distancia(vectores[v], vectores[n]))
                    del lista[maximo:]
            puntos = cercanos
        if nivel > tope:
            grafo["entrada"] = nodo  # el nodo mas alto es el punto de entrada
    return grafo


def buscar(grafo, consulta, k, ef_search):
    # Baja desde la capa mas alta; en cada una registra donde aterriza y por que. Devuelve el camino y el top-k
    capas = []
    puntos = [grafo["entrada"]]
    for capa in range(len(grafo["enlaces"]) - 1, -1, -1):
        traza = []
        ef = 1 if capa > 0 else max(ef_search, k)
        resultados, d, visitados = buscar_en_capa(grafo, consulta, puntos, ef, capa, traza)
        capas.append({"capa": capa, "entrada": puntos[0], "pasos": traza[:-1], "aterriza": resultados[0],
                      "dist": round(d[resultados[0]], 4), "visitados": sorted(visitados), "resultados": resultados[:k]})
        puntos = resultados
    return {"capas": capas, "topk": puntos[:k], "distancias": sum(len(c["visitados"]) for c in capas)}  # distancias calculadas en total (suma de las capas)


def simular(clave, pregunta, M, ef_construction, ef_search, aj=comun.AJUSTES, ruta_db=comun.DB_RUTA):
    db = abrir_db(ruta_db)
    t = comun.tablas(clave)
    filas = db.execute("SELECT v.rowid, v.embedding, c.doc_id FROM %s v JOIN %s c ON c.id = v.rowid ORDER BY v.rowid" % (t["vec"], t["chunks"])).fetchall()
    db.close()
    vectores = {rowid: struct.unpack("%df" % (len(b) // 4), b) for rowid, b, _ in filas}
    docs = {rowid: doc for rowid, _, doc in filas}
    consulta = comun.vectorizar(pregunta, aj)
    grafo = construir(vectores, M, ef_construction)
    r = buscar(grafo, consulta, aj["top_k"], ef_search)
    exacto = sorted(vectores, key=lambda n: distancia(vectores[n], consulta))[:aj["top_k"]]
    real = buscar_vector_hnsw.comparar(clave, pregunta, aj, ef_search, ruta_db)  # el motor REAL, mismos vectores y pregunta
    aristas = {(capa, min(a, b), max(a, b)) for capa, mapa in enumerate(grafo["enlaces"]) for a in mapa for b in mapa[a]}
    return {"simulacion": True, "total": len(vectores), "capas_total": len(grafo["enlaces"]), "entrada": grafo["entrada"],
            "nodos": [{"id": n, "doc": docs[n], "nivel": grafo["niveles"][n]} for n in vectores],
            "aristas": [{"capa": c, "a": a, "b": b} for c, a, b in sorted(aristas)],
            "capas": r["capas"], "topk_sim": r["topk"], "topk_exacto": exacto, "coincide": r["topk"] == exacto,
            "distancias": r["distancias"], "parametros": {"M": M, "ef_construction": ef_construction, "ef_search": ef_search},
            "real": {"ms": real["hnsw"]["ms"], "ms_bruta": real["fuerza_bruta"]["ms"], "topk": real["hnsw"]["ids"],
                     "coincide": real["coincide"], "M": buscar_vector_hnsw.M, "ef_construction": buscar_vector_hnsw.EF_CONSTRUCTION}}


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que levantamiento con barra sirve para desarrollar las nalgas?"
    for M, efc, efs in [[16, 200, 50], [4, 20, 4], [2, 4, 1]]:
        r = simular("demo24", pregunta, M, efc, efs)
        print("M=%d efc=%d efs=%d | capas %d | camino: %s | distancias %d (bruta: %d) | sim %s exacto %s | real %s" % (
            M, efc, efs, r["capas_total"], " -> ".join("c%d:%d" % (c["capa"], c["aterriza"]) for c in r["capas"]),
            r["distancias"], r["total"], r["topk_sim"], r["topk_exacto"], r["real"]["topk"]))
