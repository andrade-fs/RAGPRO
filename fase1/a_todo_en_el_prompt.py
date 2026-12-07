"""
a_todo_en_el_prompt.py: el enfoque ingenuo. Pega TODO el corpus en el prompt.

Entra: una pregunta (argumento) y el corpus completo (data/actividades.json).
Sale: la respuesta del LLM + tokens de entrada, ms y coste.
Problema que resuelve: ninguno, es el punto de partida. Funciona con 24
documentos, pero el prompt crece con el corpus: mas tokens, mas coste, mas
lento, y al final no cabe en la ventana de contexto del modelo.
Ejemplo (desde la raiz):  python -m fase1.a_todo_en_el_prompt "que rutina usa kettlebell y burpees?"
"""
import sys

import comun


def responder(pregunta, corpus, aj=comun.AJUSTES):
    # Un documento por bloque: [id] titulo: texto
    contexto = ""
    for doc in corpus:
        contexto += "[" + doc["id"] + "] " + doc["titulo"] + ": " + doc["texto"] + "\n"
    # Estimacion rapida: ~4 caracteres por token en espanol. Si no cabe en la ventana del
    # modelo (como el limite de body de Express), ni llamamos.
    if len(contexto) / 4 > aj["ventana"]:
        return {"texto": "", "tokens_entrada": round(len(contexto) / 4), "ms": 0, "coste": 0, "no_cabe": True}
    r = comun.preguntar_al_llm(pregunta, contexto, aj)
    r["n_docs"] = len(corpus)
    return r


if __name__ == "__main__":
    pregunta = sys.argv[1] if len(sys.argv) > 1 else "que rutina usa kettlebell y burpees?"
    print("1) cargando corpus...")
    corpus = comun.cargar_corpus(24)
    print("2) preguntando con los", len(corpus), "documentos en el prompt...")
    r = responder(pregunta, corpus)
    print("3) respuesta:", r["texto"])
    print("   tokens entrada:", r["tokens_entrada"], "| ms:", r["ms"], "| coste: $%.5f" % r["coste"])
