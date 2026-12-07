# RAGPRO v2: RAG sin magia, para devs de JS

El mismo corpus (24 documentos de entrenamiento y nutricion) con cuatro enfoques, de peor a mejor.
Sin frameworks: Python plano (funciones y dicts), SQLite y dos llamadas HTTP.

## Orden de lectura
| Archivo | Que ensena |
|---|---|
| `comun.py` | Lo unico compartido: cargar corpus, llamar al LLM (`fetch` a `/chat/completions`), vectorizar (`/embeddings`) |
| `fase1/a_todo_en_el_prompt.py` | Pegar todo el corpus en el prompt. Funciona... hasta que crece |
| `fase1/b_indice_local.py` | Indice invertido a mano (un dict palabra -> docs) y solo el top-k al prompt |
| `fase2/indexar.py` | Trocear, vectorizar y guardar todo en UN `.sqlite` (sqlite-vec + FTS5) |
| `fase2/buscar_vector.py` | Busqueda por significado: entiende sinonimos, falla con terminos exactos |
| `fase2/buscar_lexico.py` | Busqueda por palabras (FTS5, SQL puro): al reves |
| `fase2/buscar_hibrido.py` | Las dos + fusion RRF (~10 lineas) y luego el LLM |
| `comparar.py` | Tabla con tokens, ms, coste y acierto, con N = 24, 500 y 5000 documentos |

## Como correrlo (desde la raiz)
```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # solo sqlite-vec
cp .env.example .env     # y pon tu API key
ollama serve & ollama pull bge-m3                                    # embeddings locales

.venv/bin/python -m fase1.a_todo_en_el_prompt "que rutina usa kettlebell y burpees?"
.venv/bin/python -m fase1.b_indice_local
.venv/bin/python -m fase2.indexar 24
.venv/bin/python -m fase2.buscar_hibrido
.venv/bin/python comparar.py        # ~5 min la primera vez (indexa 5000 docs)
```
Se usa `python -m paquete.modulo` para que `import comun` funcione sin trucos de `sys.path`.

## Como se mide
- 6 preguntas fijas: 3 con sinonimos/parafrasis ("nalgas" vs "gluteo") y 3 con terminos exactos ("serrato", "kettlebell", "goblet").
- Acierto = la respuesta cita el id del documento correcto.
- Para N > 24 el relleno es sintetico y reproducible (semilla 42): frases mezcladas de los documentos que no usan las preguntas. Los documentos clave siguen intactos y se descartan frases que tocan sus temas.
- "No cabe" = el prompt estimado supera la ventana (128k tokens); no se llama al modelo.
- El coste usa la tarifa de `comun.py` (0,28 / 0,42 USD por millon de tokens); los embeddings son locales y gratis.
