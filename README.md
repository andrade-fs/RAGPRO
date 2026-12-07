# RAGPRO v2: RAG sin magia, para devs de JS

**RAG** = en vez de pasarle al LLM todos tus documentos, buscas los pocos relevantes y le pasas solo esos.
Este repo resuelve la misma pregunta con 5 formas de buscar, de peor a mejor, y las compara con numeros.
Python plano (funciones y dicts), SQLite y dos peticiones HTTP. Sin frameworks, sin clases, sin servidor.

## Orden de lectura
Cada script se lee de arriba abajo y se entiende solo; empieza por su docstring.

| # | Archivo | Que ensena |
|---|---|---|
| 1 | `comun.py` | Lo unico compartido: cargar el corpus, llamar al LLM (un `fetch` a `/chat/completions`) y vectorizar (un `fetch` a `/embeddings`) |
| 2 | `fase1/a_todo_en_el_prompt.py` | Pegar todo el corpus en el prompt. Funciona... hasta que crece |
| 3 | `fase1/b_indice_local.py` | Indice invertido a mano (un dict `palabra -> docs`) y solo el top-k al prompt. No entiende sinonimos |
| 4 | `fase2/indexar.py` | Trocear, vectorizar y guardar todo en UN archivo `.sqlite` (sqlite-vec para vectores, FTS5 para palabras) |
| 5 | `fase2/buscar_vector.py` | Busqueda por significado: entiende sinonimos, falla con terminos exactos |
| 6 | `fase2/buscar_lexico.py` | Busqueda por palabras (SQL puro): lo contrario |
| 7 | `fase2/buscar_hibrido.py` | Las dos juntas, fusionadas con RRF (~10 lineas), y luego el LLM |
| 8 | `comparar.py` | Tabla con tokens, ms, coste y acierto con 24, 500 y 5000 documentos |

## Como correrlo (desde la raiz del repo)

1. **Entorno Python** (solo hace falta `sqlite-vec`):
   ```sh
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
2. **Embeddings locales con Ollama** (gratis, no salen de tu maquina):
   ```sh
   ollama serve          # en otra terminal, si no esta ya corriendo
   ollama pull bge-m3
   ```
3. **LLM** (cualquier API compatible con OpenAI): copia la plantilla y pon tu clave.
   ```sh
   cp .env.example .env  # edita OPENCODE_GO_API_KEY (y la URL/modelo si usas otro proveedor)
   ```
   `.env` esta en `.gitignore`. Es como el `.env` de Node: `comun.py` lo lee solo.
4. **Fase 1** (no necesita indice):
   ```sh
   .venv/bin/python -m fase1.a_todo_en_el_prompt "que rutina usa kettlebell y burpees?"
   .venv/bin/python -m fase1.b_indice_local
   ```
5. **Fase 2** (primero hay que indexar, una vez):
   ```sh
   .venv/bin/python -m fase2.indexar 24
   .venv/bin/python -m fase2.buscar_vector
   .venv/bin/python -m fase2.buscar_lexico
   .venv/bin/python -m fase2.buscar_hibrido "que levantamiento con barra sirve para desarrollar las nalgas?"
   ```
6. **La comparacion completa** (~4-6 min la primera vez; despues reutiliza `index/`):
   ```sh
   .venv/bin/python comparar.py
   ```

Se usa `python -m fase1.x` (no `python fase1/x.py`) para que `import comun` funcione sin trucos de `sys.path`.

## Resultado esperado de `comparar.py`
Medias por pregunta; el coste es el total de las 6 preguntas. Es una corrida real:

| Enfoque | N | tokens | ms | coste | acierto |
|---|---:|---:|---:|---:|:---:|
| a) todo en el prompt | 24 | 2693 | 3009 | $0.0049 | 6/6 |
| b) indice local | 24 | 524 | 2527 | $0.0012 | 6/6 |
| c) solo vectores | 24 | 434 | 2465 | $0.0010 | 6/6 |
| d) solo lexico | 24 | 442 | 2560 | $0.0011 | 6/6 |
| e) hibrido | 24 | 442 | 2623 | $0.0010 | 6/6 |
| a) todo en el prompt | 500 | 41658 | 3121 | $0.0703 | 6/6 |
| b) indice local | 500 | 479 | 2603 | $0.0011 | 4/6 |
| c) solo vectores | 500 | 438 | 2561 | $0.0010 | 5/6 |
| d) solo lexico | 500 | 418 | 3208 | $0.0011 | 4/6 |
| e) hibrido | 500 | 423 | 2649 | $0.0010 | 6/6 |
| a) todo en el prompt | 5000 | ~357873 | - | - | no cabe |
| b) indice local | 5000 | 466 | 2998 | $0.0012 | 4/6 |
| c) solo vectores | 5000 | 460 | 2598 | $0.0011 | 4/6 |
| d) solo lexico | 5000 | 409 | 2813 | $0.0010 | 4/6 |
| e) hibrido | 5000 | 434 | 2544 | $0.0010 | 6/6 |

Que debe verse: "todo en el prompt" multiplica el coste por ~14 de 24 a 500 documentos y con 5000 no cabe
(el script lo detecta y no llama al modelo); el indice local y el lexico fallan con sinonimos, los vectores con terminos
exactos, y el hibrido acierta en los dos casos con el mismo coste bajo.

**Advertencias**
- El acierto puede variar **±1** entre corridas: el LLM no es determinista (aunque la busqueda si lo es) y el criterio es simple.
- Los resultados dependen del **diseno del relleno** y de las preguntas. Con un relleno que repite los temas de las preguntas,
  el hibrido tambien baja (una version anterior daba 4/6). Es una demo para ver por que hacen falta las dos busquedas, no un benchmark.
- Los ms incluyen la busqueda y la llamada al LLM (dominada por el LLM); el tiempo de indexar no cuenta.

## Como se mide
- 6 preguntas fijas: 3 con sinonimos o parafrasis ("nalgas" en vez de "gluteo") y 3 con terminos exactos ("serrato", "kettlebell", "goblet").
- Acierto = la respuesta cita el id del documento correcto.
- Para N > 24 el relleno es sintetico y reproducible (semilla 42): frases mezcladas de documentos que no usan las preguntas.
  Los documentos clave siguen intactos y se descartan las frases que tocan sus temas.
- "No cabe" = el prompt estimado supera la ventana (128k tokens); no se llama al modelo.
- Coste = tokens x tarifa de `comun.py` (0,28 / 0,42 USD por millon de tokens de entrada / salida). Los embeddings son locales y gratis.

## Frontal
Una pantalla: escribes UNA pregunta y se lanzan los 5 enfoques a la vez (5 `fetch()` del navegador; cada columna se pinta al llegar su respuesta).
```sh
.venv/bin/python servidor.py        # http://127.0.0.1:8765 (si esta ocupado: RAGPRO_PUERTO=8766 .venv/bin/python servidor.py)
```
- `servidor.py` (un `http.server` de la libreria estandar, solo en 127.0.0.1) y `web/index.html` (JS a mano, sin build ni librerias). El servidor importa `responder()` de `fase1/` y `fase2/`.
- **Columnas**: respuesta, ms (con contador mientras espera), tokens, coste, marca de "primera en terminar" y *que recupero* (ids de cada buscador y, plegados, los fragmentos que entraron al prompt; el hibrido muestra lista vector, lista lexico y fusion RRF). 1A dice "no cabe" sin llamar al modelo si el corpus supera la ventana.
- **Fuente y N**: Demo (24/500/5000), Mis documentos o Ambos. Si falta el `.sqlite`, boton "Indexar" con progreso. Indexar es un coste que se paga una vez, no por pregunta.
- **Mis documentos**: sube `.txt`/`.md` (max 2 MB c/u) a `data/subidos/` (gitignored); cada archivo es un documento. Lista con fragmentos por documento y borrar. Tras subir o borrar, "Reindexar" (la fase 1B reconstruye su dict en memoria).
- **Ajustes** (`ajustes.json`, gitignored): TOP_K, tamano de fragmento, solape, constante RRF, umbral de similitud del vector, modelos, temperatura, ventana y prompt de sistema. Cada uno explica que afecta y se puede restaurar. Cambiar fragmento, solape o modelo de embeddings marca el indice como desactualizado.
- Los scripts reciben los ajustes como un dict (`aj`) con valores por defecto, asi que siguen funcionando por consola.

**Siguiente paso (no hecho):** subir PDF/DOCX necesita una libreria para extraer el texto; se anade si hace falta.
