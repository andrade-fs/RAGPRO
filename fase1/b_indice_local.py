"""
b_indice_local.py: indice invertido hecho a mano, solo el top-k al prompt.

Entra: una pregunta, el corpus y los ajustes (top_k).
Sale: la respuesta del LLM, construida con solo los top_k documentos mas parecidos.
Problema que resuelve respecto a (a): el prompt ya no crece con el corpus,
asi que baja el coste. Pero solo encuentra palabras IDENTICAS: si preguntas
"nalgas" y el texto dice "gluteo", no lo encuentra (para eso esta la fase 2).
Ejemplo (desde la raiz):  python -m fase1.b_indice_local "que rutina usa kettlebell y burpees?"
"""
import sys
import unicodedata

import comun


def palabras(texto):
    # Normaliza para que "Gluteo", "glúteo," y "gluteo" cuenten como la misma palabra:
    # minusculas, sin tildes y sin signos. Y se quedan solo las de 4+ letras,
    # para ignorar "de", "el", "con"... que aparecen en todos los documentos.
    limpio = ""
    for letra in unicodedata.normalize("NFD", texto.lower()):  # NFD separa "u" y "´"
        if unicodedata.combining(letra):
            continue  # es una tilde suelta: se descarta
        if letra.isalnum():
            limpio += letra
        else:
            limpio += " "
    resultado = []
    for palabra in limpio.split():
        if len(palabra) >= 4:
            resultado.append(palabra)
    return resultado


def construir_indice(corpus):
    indice = {}  # dict = objeto de JS: { "kettlebell": ["r04"], "barra": ["e01", "e02", ...] }
    for doc in corpus:
        # set() = new Set(): cada palabra cuenta una vez por documento
        for palabra in set(palabras(doc["titulo"] + " " + doc["texto"])):
            indice.setdefault(palabra, []).append(doc["id"])  # indice[palabra] ??= []; .push(id)
    return indice


def buscar(indice, pregunta, aj=comun.AJUSTES):
    puntos = {}
    for palabra in set(palabras(pregunta)):
        docs = indice.get(palabra, [])
        for id_doc in docs:
            # palabra rara = mas valiosa: suma 1/(en cuantos docs aparece)
            puntos[id_doc] = puntos.get(id_doc, 0) + 1 / len(docs)
    ranking = sorted(puntos, key=puntos.get, reverse=True)  # como arr.sort((a,b)=>b-a)
    return ranking[:aj["top_k"]]


def responder(pregunta, corpus, indice, aj=comun.AJUSTES):
    por_id = {doc["id"]: doc for doc in corpus}
    ids = buscar(indice, pregunta, aj)
    contexto = ""
    fragmentos = []  # lo que entra al prompt (la UI lo muestra)
    for id_doc in ids:
        contexto += "[" + id_doc + "] " + por_id[id_doc]["titulo"] + ": " + por_id[id_doc]["texto"] + "\n"
        fragmentos.append({"id": id_doc, "texto": por_id[id_doc]["titulo"] + ": " + por_id[id_doc]["texto"]})
    if contexto == "":
        contexto = "(sin resultados)"
    r = comun.preguntar_al_llm(pregunta, contexto, aj)
    r["fragmentos"] = fragmentos
    r["listas"] = {"indice local": ids}
    return r


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que rutina usa kettlebell y burpees?"
    print("1) cargando corpus...")
    corpus = comun.cargar_corpus(24)
    print("2) construyendo indice invertido...")
    indice = construir_indice(corpus)
    print("3) buscando:", buscar(indice, pregunta))
    r = responder(pregunta, corpus, indice)
    print("4) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
