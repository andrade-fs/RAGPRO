# RAGPRO v2: RAG sin magia, para devs de JS

**RAG** = en vez de pasarle al LLM todos tus documentos, buscas los pocos relevantes y le pasas solo esos.
Este repo resuelve la misma pregunta con **5 formas de buscar**, de peor a mejor, mas una **fase 3 experimental (RLM)** donde el modelo explora el texto con codigo y una **fase 4 (MCP)** que ofrece el buscador como herramienta de un agente, y las **compara con numeros** (en terminal y en una pantalla web).
Python plano (funciones y dicts), SQLite y dos peticiones HTTP. Sin frameworks, sin clases (salvo una del servidor), sin build.
**Una excepcion, solo para una comparacion:** `fase2/buscar_vector_hnsw.py` usa `vectorlite-py` (HNSW real, sobre hnswlib) y `apsw` (driver de SQLite: vectorlite necesita SQLite >= 3.38 y el `sqlite3` de Python suele ser mas viejo) para mostrar en vivo la diferencia entre fuerza bruta e indice aproximado. Se justifica porque *es* el tema que se compara; el resto del proyecto sigue sin dependencias nuevas ([docs/14](docs/14-hnsw.md)). **La otra:** `mcp` (el SDK oficial de MCP), para la fase 4 ([docs/15](docs/15-mcp.md)) y la demo 3 como cliente ([docs/16](docs/16-demo3-mcp.md)).
Pensado para devs de JS que no conocen Python ni RAG: cada archivo se lee solo, y hay [guias en `docs/`](docs/README.md).

## La tesis
> Pegar todo el corpus en el prompt funciona con poco texto y revienta al crecer (coste x14, y luego "no cabe").
> Un indice de palabras arregla el coste pero no entiende sinonimos. Los vectores entienden sinonimos pero se despistan con terminos exactos.
> Mezclar las dos busquedas (hibrido, RRF) suele acertar donde una sola falla, con el mismo coste bajo.
>
> **Fase 3 (RLM, honesta):** en vez de buscar tu, dejas que el modelo explore el corpus (una variable de un REPL) escribiendo codigo. Escala a corpus enormes sin que el modelo raiz vea el texto, pero es la fase mas lenta y cara, y con corpus pequenos no compensa. Mira los numeros reales en [Resultado esperado](#resultado-esperado-de-compararpy) y en [docs/12](docs/12-rlm.md).

> **Fase 4 (MCP):** el mismo buscador hibrido, pero expuesto como servidor MCP (3 tools: listar fuentes, buscar, ampliar contexto) para que un agente (Claude, el MCP Inspector...) decida cuando buscar y pida mas si no le basta, en vez de recibir el contexto pegado en el prompt. Solo local, por stdio. Ver [docs/15](docs/15-mcp.md).

> **Demo 3 (MCP cliente):** lo contrario de la fase 4: la web conecta con la URL de un MCP externo cualquiera, listas sus tools, autorizas cuales puede usar el modelo, escribes instrucciones sobre ese MCP en caliente, y la respuesta mezcla el RAG hibrido (documentos fijos, citas `[id]`) con llamadas a ese MCP (contexto dinamico, citas `[mcp:tool]`). Ver [docs/16](docs/16-demo3-mcp.md).

> **Guion paso a paso:** en la pantalla, el boton *Guion paso a paso* (la exploracion libre sigue siendo la vista por defecto) recorre las fases como una charla, con los datos reales de `index/ragpro.sqlite` y las mediciones que guarda `comparar.py` en `runs/`. Ver [docs/17](docs/17-guion.md).

Cuatro palabras que saldran todo el rato (el resto, en el [glosario](docs/09-glosario.md)):
**embedding** = un texto convertido en una lista de numeros que representa su significado; **top-k** = "los k mejores resultados" (k = 4);
**FTS5 / BM25** = el buscador de palabras de SQLite y su formula de ranking; **RRF** = una formula para fusionar dos rankings usando solo las posiciones.

## Las fases y el viaje de un dato
```
                              pregunta del usuario
                                      |
        +-----------------------------+-------------------------------+
        |  FASE 1 (sin base de datos) |   FASE 2 (indice en UN .sqlite) |
        |                             |                                 |
   1A todo el corpus            1B indice de palabras       vector        palabras (FTS5)      hibrido
   en el prompt                 a mano (un dict)       (sqlite-vec)       (BM25)            vector + palabras
        |                             |                     |               |             (cada uno pide 20, RRF -> 4)
        |                       top 4 documentos        top 4 fragmentos  top 4 fragmentos   top 4 fragmentos
        +-----------------------------+-----------------+---------------+---------+-------------+
                                      |
                  prompt = instrucciones + [id] texto de lo recuperado + pregunta
                                      |
                           LLM (POST /chat/completions)
                                      |
                       respuesta citando ids: "...[e09]"

   FASE 3 (RLM, opt-in): el corpus NO va al prompt: es la variable `contexto` de un REPL (proceso hijo aislado)
      pregunta --> [ modelo raiz escribe codigo --> el REPL lo ejecuta --> salida TRUNCADA vuelve al modelo ] x N
                         \--> llm_query(trozo) --> sub-modelo (la llamada la hace el padre, el hijo no tiene red) --> final(respuesta)
```
Y como llega un documento al indice (una sola vez, antes de preguntar), en `fase2/indexar.py`:
```
data/actividades.json --> trocear() --> fragmentos de ~350 car. --> Ollama/bge-m3 --> vectores (1024 numeros)
 (o tus .txt/.md)                              |                                          |
                                               +--> tabla <clave>_chunks (texto) <-- mismo rowid --> <clave>_vec (vectores)
                                               +--> tabla <clave>_fts (indice de palabras)   (mismo rowid tambien)
```

## Requisitos
- **Python 3.9 o superior** (probado con 3.15). En **macOS usa el Python de Homebrew** (`brew install python`): el de Apple no permite cargar extensiones de SQLite y `sqlite-vec` fallaria.
- **Ollama** ([ollama.com](https://ollama.com)) con el modelo `bge-m3` (embeddings locales, gratis). Descarga ~1.2 GB.
- Una **API key** de un LLM compatible con OpenAI (por defecto, OpenCode Go; cualquier proveedor con `/chat/completions` sirve).
- `curl` (solo lo usa `scripts/check.sh`). Nada de Node, Docker ni bases de datos externas.

## Puesta en marcha (copia y pega, desde la raiz del repo)
```sh
# 1) Entorno Python aislado (como node_modules, pero para Python) y sus dependencias
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2) Tu clave del LLM (el .env esta en .gitignore y no se sube nunca)
cp .env.example .env            # y edita OPENCODE_GO_API_KEY

# 3) Embeddings locales: en OTRA terminal deja Ollama corriendo...
ollama serve                    # (si ya esta corriendo, te dira que el puerto esta en uso: esta bien)
#    ...y baja el modelo una vez
ollama pull bge-m3

# 4) Comprueba que no falta nada y que el codigo esta sano (no gasta tokens)
sh scripts/check.sh
.venv/bin/python scripts/smoke.py

# 5) Construye el indice de los 24 documentos de ejemplo (unos segundos)
.venv/bin/python -m fase2.indexar 24

# 6) Levanta la pantalla
.venv/bin/python servidor.py    # abre http://127.0.0.1:8765
```
Comandos con `.venv/bin/python` en vez de `python`: asi usas el Python del entorno sin "activarlo". Si prefieres activarlo (`source .venv/bin/activate`), despues basta con `python` y `pip`.
**Siempre desde la raiz del repo**: `comun.py` busca `.env` y `data/` con rutas relativas.
**Windows:** los comandos de arriba son para macOS/Linux. En Windows usa WSL, o cambia `.venv/bin/python` por `.venv\\Scripts\\python` y ejecuta a mano lo que hace `scripts/check.sh` (es un script `sh`).

**Variables de entorno opcionales** (ademas de las del `.env`; se pasan por delante del comando, p. ej. `RAGPRO_PUERTO=8766 .venv/bin/python servidor.py`):
| Variable | Para que | Por defecto |
|---|---|---|
| `RAGPRO_PUERTO` | Puerto del servidor de la pantalla | `8765` |
| `RAGPRO_HOST` | Interfaz en la que escucha. `0.0.0.0` = abrirlo desde el movil u otro equipo de tu red (ojo: sin autenticacion, solo en redes de confianza) | `127.0.0.1` (solo tu maquina) |
| `RAGPRO_MCP_HOSTS` | Lista (separada por comas) de hosts a los que la demo 3 puede conectarse; defensa contra SSRF ([docs/16](docs/16-demo3-mcp.md)) | vacia = cualquier host `http(s)` |

**Primera visita (5 minutos):** (1) escribe una pregunta o pulsa un ejemplo (*Sinonimo: "nalgas"*): las columnas se rellenan solas (ver [Frontal](#frontal)); (2) pulsa **Guion paso a paso** (arriba a la derecha) para el recorrido guiado de las fases, con el "por que" de cada una ([docs/17](docs/17-guion.md)); (3) para probar la demo 3 (MCP) levanta en otra terminal `.venv/bin/python scripts/mcp_pruebas.py` y pega `http://127.0.0.1:8001/mcp` en su panel ([docs/16](docs/16-demo3-mcp.md)).
Las tablas *Compara* del guion salen de `runs/comparar_demo.json` y `runs/comparar_demo2.json`, que vienen **versionados como snapshot de ejemplo** (una corrida real), asi que ya ves datos sin gastar tokens. `comparar.py` (opcional, ~5 min y gasta tokens del LLM; ver mas abajo) los regenera con tus propias mediciones; la tabla en texto esta en [Resultado esperado](#resultado-esperado-de-compararpy).
Si algo falla, mira [Troubleshooting](#troubleshooting).

## Mapa del repo
```
README.md                      esta puerta de entrada
docs/                          17 guias cortas + ruta de aprendizaje y ejercicios (empieza por docs/README.md)
comun.py                       lo compartido: cargar corpus (+relleno sintetico), llamar al LLM, vectorizar, ajustes por defecto
fase1/a_todo_en_el_prompt.py   1A: pegar TODO el corpus en el prompt (y detectar "no cabe")
fase1/b_indice_local.py        1B: indice de palabras a mano (un dict palabra -> documentos)
fase2/indexar.py               trocear + vectorizar + guardar todo en index/ragpro.sqlite (tres tablas por indice: <clave>_chunks, _vec, _fts)
fase2/buscar_vector.py         busqueda por significado (sqlite-vec, fuerza bruta)
fase2/buscar_vector_hnsw.py    la misma busqueda con indice HNSW (vectorlite): solo para compararlas, ver docs/14
fase2/buscar_lexico.py         busqueda por palabras (FTS5, BM25)
fase2/buscar_hibrido.py        las dos fusionadas con RRF
fase3/rlm.py                   fase 3 (RLM): el modelo explora el corpus con codigo en un REPL aislado (proceso hijo)
fase5/cliente_mcp.py           fase 5 = "demo 3" en la pantalla: cliente MCP (conecta a un MCP externo, tools autorizadas, bucle con function-calling)
scripts/mcp_pruebas.py         MCP de juguete por HTTP, sin auth, para probar la demo 3
fase4/servidor_mcp.py          fase 4 (MCP): servidor MCP por stdio con 3 tools sobre el hibrido (listar_fuentes, buscar_documentos, ampliar_contexto)
comparar.py                    las 5 fases con 6 preguntas fijas y N = 24, 500 y 5000: tabla final
servidor.py                    backend de la pantalla (http.server de la libreria estandar, solo 127.0.0.1)
web/index.html                 la pantalla entera: HTML + CSS + JS a mano, sin librerias
scripts/check.sh               comprueba el entorno y dice que falta (sin imprimir secretos)
scripts/smoke.py               25 pruebas offline (sin LLM ni Ollama; RLM con un LLM falso)
data/actividades.json          los 24 documentos de ejemplo (ejercicios, rutinas, nutricion)
data/demo2/                    corpus realista: 37 documentos largos escritos a mano (ver Demo 2 abajo)
data/subidos/                  tus .txt/.md subidos desde la pantalla (se crea solo; en .gitignore)
index/ragpro.sqlite           UNA base con todos los indices (tablas <clave>_*, mas indices_meta); index/hnsw/ = grafos HNSW derivados (se crea solo; en .gitignore)
ajustes.json                   ajustes del panel (se crea solo; en .gitignore)
.env / .env.example            configuracion y claves (.env es tuyo y no se sube)
requirements.txt               dependencias de Python con version fijada (sqlite-vec; vectorlite-py + apsw solo para la comparacion HNSW; mcp solo para la fase 4)
```

## Orden de lectura
Cada script se lee de arriba abajo y se entiende solo; empieza por su docstring (que entra, que sale, que problema resuelve).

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
| 9 | `fase3/rlm.py` | RLM: el corpus como variable de un REPL aislado, bucle codigo -> salida, sub-llamadas, topes y seguridad |
| 10 | `fase4/servidor_mcp.py` | MCP: el mismo RAG como herramientas que un agente decide llamar; `ampliar_contexto` para pedir mas |
| 11 | `servidor.py` y `web/index.html` | La pantalla: backend y frontend |

Para las fases sueltas por terminal (cada una acepta una pregunta como argumento):
```sh
.venv/bin/python -m fase1.a_todo_en_el_prompt "que rutina usa kettlebell y burpees?"
.venv/bin/python -m fase1.b_indice_local
.venv/bin/python -m fase2.buscar_vector
.venv/bin/python -m fase2.buscar_lexico
.venv/bin/python -m fase2.buscar_hibrido "que levantamiento con barra sirve para desarrollar las nalgas?"
.venv/bin/python -m fase3.rlm "que ejercicio trabaja el serrato?" 24   # RLM: varias llamadas encadenadas; el 2o argumento es N
.venv/bin/python fase4/servidor_mcp.py   # fase 4: servidor MCP (stdio); se prueba con el Inspector o un cliente MCP, ver docs/15
.venv/bin/python comparar.py     # ~5 min la primera vez: indexa 24+500+5000 docs y hace ~80 llamadas al LLM
```
Se usa `python -m fase1.x` (no `python fase1/x.py`) para que `import comun` funcione sin trucos de `sys.path` (ver [docs/10](docs/10-python-para-devs-js.md)).

## Resultado esperado de `comparar.py`
Medias por pregunta; el coste es el total de las 6 preguntas. Es una corrida real (hibrido con `candidatos` = 20; la version anterior, con cada buscador limitado a `top_k`, dio los mismos aciertos: hibrido 6/6 en 24, 500 y 5000; vectores 6/5/4; lexico 6/4/4):

| Enfoque | N | tokens | ms | coste | acierto |
|---|---:|---:|---:|---:|:---:|
| a) todo en el prompt | 24 | 2693 | 4717 | $0.0048 | 6/6 |
| b) indice local | 24 | 522 | 4752 | $0.0012 | 6/6 |
| c) solo vectores | 24 | 434 | 4651 | $0.0010 | 6/6 |
| d) solo lexico | 24 | 442 | 4321 | $0.0010 | 6/6 |
| e) hibrido | 24 | 425 | 4825 | $0.0010 | 6/6 |
| f) RLM (fase 3) | 24 | 4137 | 23717 | $0.0081 | 11/12 * |
| a) todo en el prompt | 500 | 41658 | 5009 | $0.0703 | 6/6 |
| b) indice local | 500 | 479 | 5019 | $0.0011 | 4/6 |
| c) solo vectores | 500 | 438 | 4352 | $0.0010 | 5/6 |
| d) solo lexico | 500 | 418 | 6279 | $0.0014 | 4/6 |
| e) hibrido | 500 | 426 | 3382 | $0.0010 | 6/6 |
| f) RLM (fase 3) | 500 | 5707 | 33184 | $0.0124 | 10/12 * |
| a) todo en el prompt | 5000 | ~357873 | - | - | no cabe |
| b) indice local | 5000 | 466 | 4026 | $0.0012 | 4/6 |
| c) solo vectores | 5000 | 460 | 3137 | $0.0010 | 4/6 |
| d) solo lexico | 5000 | 409 | 3483 | $0.0011 | 4/6 |
| e) hibrido | 5000 | 439 | 2986 | $0.0010 | 6/6 |
| f) RLM (fase 3) | 5000 | 5047 | 36518 | $0.0101 | 12/12 * |

\* **RLM (fase 3)**: tokens = totales (modelo raiz + sub-llamadas); acierto sobre **12** (2 ejecuciones por pregunta; no es determinista); ms inflados (se midio con tres benchmarks y la pantalla a la vez; una ejecucion suelta tarda ~8 s con N = 24 y ~25 s con N = 5000); 0 sub-llamadas en las 36 ejecuciones (el modelo usa `re`, un grep escrito por el LLM); 4-5 iteraciones de media. Se lanza con `python comparar.py rlm`.
**Lectura honesta:** con 24 documentos RLM **empeora** (mas tokens que pegar todo, mas lento, 11/12); con 500 gasta ~7 veces menos que 1A pero ~13 veces mas que el hibrido; con 5000 acierta 12/12 donde 1A no cabe, pero el hibrido tambien acierta con ~440 tokens. Su ventaja es **no necesitar indice**. Detalle y fallos observados en [docs/12](docs/12-rlm.md).

Que debe verse: "todo en el prompt" multiplica el coste por ~14 de 24 a 500 documentos y con 5000 no cabe
(el script lo detecta y no llama al modelo); el indice local y el lexico fallan con sinonimos, los vectores con terminos
exactos, y el hibrido suele acertar donde una sola busqueda falla, con el mismo coste bajo (en esta corrida, 6/6 en los tres tamanos; no es una garantia).

### Honestidad sobre estos numeros
- **Son solo 6 preguntas** y el **acierto varia ±1 entre corridas** (la busqueda es determinista; el LLM no, y el criterio es simple: "la respuesta cita el id correcto").
- El **relleno es sintetico** (frases mezcladas con semilla 42 de documentos que no tocan los temas de las preguntas). Con un relleno que repitiera esos temas el hibrido tambien baja (una version anterior daba 4/6). Es una demo para ver por que hacen falta las dos busquedas, **no un benchmark**.
- Los **ms** son casi todo la llamada al LLM, no la busqueda: no se pueden comparar entre fases (la pantalla solo marca "mas rapida" si la diferencia supera el 10 %).
- **El caso del pecho** ("que ejercicio es mejor para pecho", N=24) destapo un fallo que la tabla no veia: con cada buscador limitado a `top_k` (4), el documento correcto `e03` estaba 4o en las palabras, el vector no lo traia y la fusion RRF lo dejaba fuera.
  Se arreglo separando **`candidatos`** (20: cuantos resultados pide cada buscador antes de mezclar) de **`top_k`** (4: cuantos recibe el modelo). Aun asi el modelo siguio diciendo NO ENCONTRADO en esa corrida (la pregunta pide "el mejor" y el texto no lo afirma): recuperar mejor no garantiza responder mejor. Detalle en [docs/05](docs/05-hibrido-rrf-candidatos.md).
- Para ver el patron **sin ruido del LLM** (solo "el documento correcto, entra en el top-4?") hay una tabla determinista en [docs/07](docs/07-medir-y-evaluar.md).
- Coste = tokens x tarifa fija de `comun.py` (0,28 / 0,42 USD por millon de tokens de entrada / salida). Los embeddings son locales y gratis; el tiempo de indexar no cuenta.
- "No cabe" = el prompt estimado (caracteres / 4) supera la ventana de 128.000 tokens; no se llama al modelo.

## Demo 2: corpus realista
`data/demo2/` es un **segundo corpus** del mismo dominio (ejercicio y fitness), para ver como se comporta el RAG con **texto de verdad** y no con el sintetico: **37 documentos escritos a mano**, de 1.200 a 3.000 caracteres (varios parrafos), ~190 fragmentos y ~13.000 tokens. Lleva a proposito lo que tiene un documento real: secciones irrelevantes (parking, cookies), **redundancia** entre dos documentos y **datos que se contradicen o estan desactualizados** (proteina 2019 frente a 2024, aforo de la sala 25 frente a 18). Conserva los ids de las preguntas de siempre y anade dos que solo tienen sentido con documentos densos: una respuesta **enterrada en el parrafo 5** de un documento largo y otra con **dos fuentes que se contradicen**.
- **Como se usa:** frontal -> *Corpus* -> **Demo 2 (realista)** -> **Indexar** (~3 s, indice propio, clave `demo2`, tablas `demo2_*` en `index/ragpro.sqlite`); o `.venv/bin/python comparar.py demo2`. No tiene variantes de N.
- **Medido** (1 corrida, 8 preguntas): 1A 8/8 con **14.691 tokens** (con 24 docs sinteticos, 2.693); 1B 6/8; vectores 8/8; **lexico 5/8** (pierde los sinonimos, como a N = 500 pero con 37 documentos); hibrido 8/8 con 466 tokens; RLM 15/16 con 5.766 tokens. En la pregunta con contradiccion, vector/lexico/hibrido citaron **los dos documentos** y señalaron la discrepancia.
- **Que se espera que se note:** el texto pesa mas que el numero de documentos (1A se dispara con solo 37), mas ruido y fragmentos repetidos del mismo documento en el top-k, y la contradiccion que la busqueda no resuelve.
- **Origen:** texto escrito a mano (no generado por plantilla, no copiado de la web): sin depender de red ni de licencias. Cada documento lo dice en su ultima linea. Detalle, tabla de lo que lleva cada documento y lectura honesta en [docs/13](docs/13-demo2.md).

## Frontal
Una pantalla: escribes UNA pregunta y se lanzan los 5 enfoques a la vez (5 `fetch()` del navegador; cada columna se pinta al llegar su respuesta). Se levanta con `.venv/bin/python servidor.py` (paso 6 de arriba).
- `servidor.py` (un `http.server` de la libreria estandar, solo en 127.0.0.1) y `web/index.html` (JS a mano, sin build ni librerias). El servidor importa `responder()` de `fase1/` y `fase2/`.
- **Columnas**: titulo, una frase que explica la fase y un badge con su tipo de busqueda; respuesta, ms (con contador mientras espera), tokens, coste, marcas de "mas rapida", "menos tokens" y "acierta" (esta ultima solo en los 3 ejemplos, que llevan el id esperado; las marcas de tiempo/tokens solo si sacan mas de un 10 % a la siguiente) y *que recupero*: ids de cada buscador y, plegados, los fragmentos que entraron al prompt. El hibrido muestra `vector (20)`, `lexico (n)` y `fusion RRF (4)` lado a lado, con en negrita los candidatos que llegaron a la fusion. 1A dice "no cabe" sin llamar al modelo si el corpus supera la ventana.
- **Corpus y N**: Demo (24/500/5000), **Demo 2 (realista)** (corpus fijo: el selector de N se oculta y sale una nota), Mis documentos o Ambos. Si falta el `.sqlite`, boton **Indexar** con progreso. Indexar es un coste que se paga una vez por corpus, no por pregunta.
- **Mis documentos**: sube `.txt`/`.md` (max 2 MB c/u) a `data/subidos/`; cada archivo es un documento (id = nombre sin extension, titulo = primera linea). Lista con fragmentos por documento y borrar. Tras subir o borrar, **Reindexar** (la fase 1B reconstruye su dict en memoria).
- **3 · RLM** (sexta columna): **opt-in** porque es lento y caro (varias llamadas encadenadas). Marca *Incluir 3 · RLM* o pulsa *Lanzar RLM* en su columna; con N = 500 o 5000 nunca arranca solo. Muestra la respuesta, metricas TOTALES (raiz + sub-llamadas), los topes agotados si los hay y la **traza** (codigo, salida y sub-llamadas por iteracion); su **vista de flujo** dibuja el bucle real y cada iteracion se puede abrir. Detalle en [docs/12](docs/12-rlm.md).
- **Ajustes** (panel lateral, `ajustes.json`): TOP_K, candidatos del hibrido, tamano de fragmento, solape, constante RRF, umbral de similitud del vector, modelos, temperatura, ventana, prompt de sistema y los de RLM (iteraciones, sub-llamadas, timeout, salida maxima, modelo raiz y de sub-llamadas). Cada uno explica que afecta, muestra su defecto, se resalta si lo cambias y se puede restaurar. Cambiar fragmento, solape o modelo de embeddings marca el indice como desactualizado ([docs/08](docs/08-ajustes.md)).
- Los scripts reciben los ajustes como un dict (`aj`) con valores por defecto, asi que siguen funcionando por consola.

**Siguiente paso (no hecho):** subir PDF/DOCX necesita una libreria para extraer el texto; se anade si hace falta.

## Troubleshooting
Primero: `sh scripts/check.sh` te dice exactamente que falta.

| Sintoma | Causa y arreglo |
|---|---|
| `python: command not found` / `pip: command not found` | En muchos sistemas solo existe `python3`. Usa `python3 -m venv .venv` y despues `.venv/bin/python` y `.venv/bin/pip` (dentro del venv `python` si existe). |
| `ModuleNotFoundError: No module named 'sqlite_vec'` | Estas usando el Python del sistema, no el del entorno. Usa `.venv/bin/python ...` (o `source .venv/bin/activate`) y, si no instalaste las dependencias, `.venv/bin/pip install -r requirements.txt`. |
| `AttributeError: 'sqlite3.Connection' object has no attribute 'enable_load_extension'` (o `not authorized`) | Tu Python se compilo sin soporte de extensiones de SQLite (el de Apple/macOS, algunos pyenv). Instala uno que si lo tenga (`brew install python`), borra `.venv` y recrealo con ese: `rm -rf .venv && /opt/homebrew/bin/python3 -m venv .venv`. |
| `HTTP Error 401: Unauthorized` al preguntar (o error 401 en una columna de la pantalla) | Falta `.env` o la clave esta vacia/incorrecta. `cp .env.example .env`, pon `OPENCODE_GO_API_KEY`, reinicia el servidor (la clave se lee al arrancar). `sh scripts/check.sh` lo verifica sin mostrarla. |
| Las columnas 1A/1B funcionan pero Vector/Palabras/Hibrido dicen **"Falta el indice"** | No has indexado ese corpus: `.venv/bin/python -m fase2.indexar 24` o el boton **Indexar** de la pantalla. |
| `URLError: <urlopen error [Errno 61] Connection refused>` al indexar o preguntar con vectores | Ollama no esta corriendo. En otra terminal: `ollama serve`. |
| `HTTP Error 404: Not Found` al vectorizar | Ollama esta corriendo pero no tiene el modelo: `ollama pull bge-m3` (una vez; comprueba con `ollama list`). Si el modelo del `.env` (`RAGPRO_EMBED_MODEL`) es otro, bajalo con ese nombre. |
| `HTTP Error 404: Not Found` al llamar al LLM (no al vectorizar) | La URL base o el nombre del modelo del LLM no existen en tu proveedor: revisa `RAGPRO_BASE_URL` y `RAGPRO_MODEL` en `.env`. |
| `OSError: [Errno 48] Address already in use` al arrancar el servidor | El puerto 8765 esta ocupado. Usa otro: `RAGPRO_PUERTO=8766 .venv/bin/python servidor.py` y abre ese puerto. (Para ver quien lo usa: `lsof -nP -iTCP:8765 -sTCP:LISTEN`.) |
| La pantalla dice **"Indice desactualizado: reindexa"** | Cambiaste el tamano de fragmento, el solape, el modelo de embeddings o subiste/borraste documentos. Pulsa **Reindexar**; hasta entonces el indice viejo sigue respondiendo. |
| `sqlite3: command not found` | No hace falta el comando `sqlite3`: Python ya lleva SQLite dentro. Solo lo necesitas si quieres curiosear el `.sqlite` desde terminal (ver [docs/06](docs/06-el-sqlite-por-dentro.md)); y ahi no veras `vec_chunks` sin la extension `sqlite-vec`. |
| `no such module: vec0` | Estas abriendo el `.sqlite` sin cargar la extension sqlite-vec (por ejemplo con el `sqlite3` de la terminal). Usa `abrir_db()` de `fase2/indexar.py` desde Python. |
| `FileNotFoundError: data/actividades.json` | Estas ejecutando desde otra carpeta. Ejecuta siempre desde la raiz del repo. |
| RLM tarda minutos, gasta mucho o termina con "topes agotados" | Es normal: cada iteracion es una llamada al modelo y reenvia toda la conversacion; con N grande las sub-llamadas leen trozos del corpus. Baja el N, el maximo de iteraciones/sub-llamadas (Ajustes) o usa un modelo mas barato en "Modelo de sub-llamadas". Mira la traza para ver donde se va el tiempo ([docs/12](docs/12-rlm.md)). |
| RLM: `TimeoutError ... se mato el proceso` en la traza | El codigo del modelo tardo mas del timeout (5 s) y se mato su proceso (se pierden sus variables, pero el contexto se recarga). Sube "Timeout por ejecucion" si el corpus es enorme. |
| Indexar 5000 tarda mucho | Normal la primera vez (~5.000 fragmentos, decenas de segundos a minutos segun tu maquina). Se paga una vez; despues se reutiliza `index/`. |

Si cambias de modelo de embeddings en `.env`, **reindexa** todo (los vectores de modelos distintos no son comparables).
