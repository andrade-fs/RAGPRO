# 09 · Glosario (con analogias de JS)

Orden alfabetico. Cada termino dice donde aparece en el repo.

**Alucinacion**: el modelo inventa una respuesta que suena bien pero no esta en los datos. Es lo que se quiere evitar: por eso el prompt de sistema dice "usando SOLO el contexto... di NO ENCONTRADO". Pregunta de prueba: "por que el cielo es azul?" (fuera de corpus).

**Ajustes** (`aj`): el dict de parametros (top_k, fragmento, rrf...) que reciben las funciones. Analogia: el objeto `options` de una funcion JS. Ver [08](08-ajustes.md).

**API compatible con OpenAI**: cualquier servicio que acepte `POST /chat/completions` con el mismo JSON. `comun.preguntar_al_llm` es un `fetch` a esa ruta; por eso puedes cambiar de proveedor solo con `.env`.

**BM25**: formula de puntuacion de busqueda por palabras: premia palabras raras, repetidas y fragmentos cortos. La usa FTS5. [04](04-busqueda-lexica-bm25-fts5.md).

**Candidatos**: cuantos resultados pide cada buscador al hibrido antes de mezclar (20). No confundir con `top_k`. [05](05-hibrido-rrf-candidatos.md).

**Chunk / fragmento**: trozo de un documento que se indexa y recupera como unidad. [03](03-chunking.md).

**Corpus**: el conjunto de documentos donde se busca. Aqui: 24 reales (`data/actividades.json`), mas relleno inventado, mas los que subas.

**Coseno (similitud coseno)**: medida de parecido entre dos vectores: 1 = misma direccion. [02](02-embeddings.md).

**Embedding / vector**: lista de numeros (1024) que representa el significado de un texto; textos parecidos dan vectores parecidos. [02](02-embeddings.md).

**FTS5**: modulo de SQLite que crea un indice de palabras y permite buscarlas con `MATCH` y ordenar por BM25. [04](04-busqueda-lexica-bm25-fts5.md).

**Hibrido**: vector + palabras fusionados con RRF. [05](05-hibrido-rrf-candidatos.md).

**Indice**: estructura precalculada para buscar rapido sin recorrer todo (como el indice de un libro, o un `Map` en vez de `array.find`). Aqui: el dict de 1B o el `.sqlite` de la fase 2.

**Indice invertido**: indice `palabra -> documentos que la contienen`. [04](04-busqueda-lexica-bm25-fts5.md).

**Indexar / Reindexar**: construir el indice (trocear, vectorizar, guardar). Se paga una vez, no por pregunta. Reindexar = rehacerlo porque cambiaron los documentos o los ajustes.

**LLM**: modelo de lenguaje (el que redacta la respuesta). Aqui se llama por API.

**Lexico**: "de palabras" (busqueda que mira las palabras literales, no el significado).

**Normalizar**: dejar el texto en una forma comun antes de comparar (minusculas, sin tildes, sin signos), como `toLowerCase()` + quitar acentos. `palabras()` en `b_indice_local.py`.

**Ollama**: programa que ejecuta modelos de IA en tu maquina y expone una API HTTP local (`127.0.0.1:11434`). Aqui sirve el modelo de embeddings **bge-m3**.

**Prompt**: el texto que se envia al LLM. Aqui: un mensaje de sistema (instrucciones) + el contexto + la pregunta.

**RAG**: *Retrieval-Augmented Generation*: recuperar los documentos relevantes y dar solo esos al LLM para que genere la respuesta. [01](01-que-es-rag.md).

**REPL**: *Read-Eval-Print Loop*: una consola donde escribes codigo, se ejecuta y ves el resultado, conservando las variables entre comandos (como la consola del navegador o `node` sin argumentos). En RLM el REPL es un proceso hijo de Python al que el modelo le manda codigo. [12](12-rlm.md).

**Recall (recuperacion)**: de los documentos que *debian* encontrarse, que fraccion se encontro. En esta demo: "el documento correcto, esta entre los top-k?" (tabla de [07](07-medir-y-evaluar.md)). Si el recall falla, el modelo no tiene de donde contestar bien.

**rowid**: el numero de fila que SQLite asigna a cada fila; aqui es el "id de fragmento" que une `<clave>_chunks`, `<clave>_vec` y `<clave>_fts`. [06](06-el-sqlite-por-dentro.md).

**RLM**: *Recursive Language Model* (Zhang, Kraska y Khattab, arXiv 2512.24601): el texto largo vive como variable de un REPL y el modelo lo explora escribiendo codigo y llamando a sub-modelos, en vez de recibirlo en el prompt. Es la fase 3 de este repo. [12](12-rlm.md).

**RRF**: *Reciprocal Rank Fusion*: mezcla listas ordenadas sumando `1/(60 + posicion)`; ignora las puntuaciones. [05](05-hibrido-rrf-candidatos.md).

**Sub-llamada** (`llm_query`): en RLM, una pregunta que el codigo del modelo hace a OTRO modelo (el sub-modelo) sobre un trozo del texto. Analogia: un `await fetch` dentro del script que escribio el modelo; pero quien hace el fetch es el proceso padre, no el hijo. [12](12-rlm.md).

**Solape (overlap)**: caracteres que se repiten entre fragmentos vecinos. [03](03-chunking.md).

**sqlite-vec**: extension de SQLite que guarda vectores y busca los mas cercanos (`vec0`). Es la unica dependencia de Python (`requirements.txt`).

**Traza**: el registro de lo que hizo RLM en una consulta: por iteracion, el codigo del modelo, la salida (truncada) y las sub-llamadas con su pregunta y respuesta. La pantalla la muestra plegada en la columna y como grafo en la vista de flujo. [12](12-rlm.md).

**Temperatura**: aleatoriedad del modelo (0 = casi determinista).

**Token**: trozo de texto que cuenta el modelo (aprox. 4 caracteres en espanol); es la unidad de coste y de limite de contexto.

**Top-k**: "los k mejores". Aqui k = 4: cuantos fragmentos se mandan al modelo. [08](08-ajustes.md).

**Umbral de similitud**: similitud minima que debe tener un fragmento del vector para no descartarse. 0 = desactivado.

**Ventana de contexto**: maximo de tokens que el modelo admite en un prompt (128000 por defecto aqui). Si el corpus no cabe, la fase 1A dice "no cabe".
