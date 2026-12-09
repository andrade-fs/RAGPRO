# Docs: ruta de aprendizaje

Guias cortas, con ejemplos reales de este mismo repo. Cada una dice al principio que debes haber leido antes. Si solo tienes 20 minutos: lee 01, haz el ejercicio 1 y lee 05.

## Mapa de fases: que es cada una y por que existe
Cada fase nace de que la anterior se rompe en algo concreto. Leelas como una historia, no como un catalogo:
| Fase (carpeta) | La pregunta que responde | Por que hace falta la siguiente | Guia |
|---|---|---|---|
| **1A** `fase1/a_todo_en_el_prompt.py` | "Y si le paso todo y ya?" | Funciona con 24 documentos; con 500 el coste se multiplica por ~14 y con 5000 no cabe en la ventana del modelo | [01](01-que-es-rag.md) |
| **1B** `fase1/b_indice_local.py` | "Y si solo le paso lo relevante, buscando por palabras?" | Entiende palabras exactas, no sinonimos ("nalgas" no encuentra "gluteo"); un dict en memoria tampoco persiste ni escala | [01](01-que-es-rag.md), [04](04-busqueda-lexica-bm25-fts5.md) |
| **2** `fase2/` | "Y si busco por significado (vectores) y por palabras (FTS5), con el indice guardado en un solo `.sqlite`?" | Los vectores fallan con terminos raros ("serrato"), las palabras con sinonimos: por eso el **hibrido** (RRF) mezcla ambos. Con muchisimos vectores la fuerza bruta se hace lenta: [HNSW](14-hnsw.md) | [02](02-embeddings.md), [03](03-chunking.md), [05](05-hibrido-rrf-candidatos.md), [06](06-el-sqlite-por-dentro.md), [14](14-hnsw.md) |
| **3** `fase3/rlm.py` (RLM) | "Y si no busco yo, sino que dejo al modelo explorar el texto con codigo?" | No necesita indice y escala a corpus enormes, pero es lento y caro: con corpus pequenos no compensa (los numeros, en el README) | [12](12-rlm.md) |
| **4** `fase4/servidor_mcp.py` | "Y si el buscador es una herramienta que un agente decide usar (y puede pedir mas contexto)?" | Cambia quien lleva el volante: el modelo, no tu programa. Pero solo cubre documentos fijos | [15](15-mcp.md) |
| **5 / demo 3** `fase5/cliente_mcp.py` | "Y si ademas necesito datos vivos de otro sistema?" | Lo contrario de la 4: RAGPRO conecta con un MCP externo y mezcla su contexto dinamico (`[mcp:tool]`) con el RAG fijo (`[id]`) | [16](16-demo3-mcp.md) |
| **Guion / playbook** `web/index.html` (`#guion`) | "Como se lo cuento a alguien en 15 minutos?" | Recorre todo lo anterior en 8 pasos con tus datos reales y tus mediciones | [17](17-guion.md) |

La numeracion de las carpetas (`fase1`...`fase5`) es historica; en la pantalla y en estas guias la fase 5 se llama "demo 3". Si solo quieres entender RAG, para en la fase 2; 3, 4 y 5 son extensiones.

## Orden recomendado
| # | Guia | Responde a |
|---|---|---|
| 0 | [README principal](../README.md) | Que es, como levantarlo, mapa del repo |
| 1 | [01 · Que es RAG](01-que-es-rag.md) | El problema y las tres respuestas (pegar todo / indice de palabras / vectores) |
| 2 | [02 · Embeddings](02-embeddings.md) | Que es un vector, similitud coseno, por que un modelo local |
| 3 | [03 · Chunking](03-chunking.md) | Por que se trocea; tamano y solape; que hace `trocear()` |
| 4 | [04 · Busqueda lexica](04-busqueda-lexica-bm25-fts5.md) | Indice invertido a mano, FTS5 y BM25 |
| 5 | [05 · Hibrido, RRF y candidatos](05-hibrido-rrf-candidatos.md) | Mezclar rankings; el caso del pecho |
| 6 | [06 · El SQLite por dentro](06-el-sqlite-por-dentro.md) | Las 3 tablas y el `rowid` |
| 7 | [07 · Medir y evaluar](07-medir-y-evaluar.md) | Que mide `comparar.py` y sus limites |
| 8 | [08 · Ajustes](08-ajustes.md) | Cada parametro y su efecto real |
| 9 | [11 · La vista de flujo](11-vista-de-flujo.md) | Ver por dentro cada fase con el dato real de tu pregunta; como anadir un nodo |
| 10 | [12 · RLM (fase 3)](12-rlm.md) | El texto como variable de un REPL: el bucle, cuando compensa y cuando no, y la seguridad de ejecutar codigo del modelo |
| 11 | [13 · Demo 2: corpus realista](13-demo2.md) | El segundo corpus (37 documentos largos, con ruido, redundancia y contradicciones), de donde sale y que se nota distinto |
| 12 | [14 · HNSW](14-hnsw.md) | Fuerza bruta frente a un indice HNSW real: que es, por que no hace falta en esta demo y cuando si |
| 13 | [15 · MCP (fase 4)](15-mcp.md) | El RAG como herramienta de un agente: servidor MCP con 3 tools (listar, buscar hibrido, ampliar contexto), como probarlo con el Inspector o un cliente real |
| 14 | [16 · Demo 3: RAG + MCP externo](16-demo3-mcp.md) | RAGPRO como cliente de un MCP cualquiera: autorizar tools, instrucciones en caliente, citas `[id]` vs `[mcp:tool]`, riesgos |
| 15 | [17 · El guion paso a paso](17-guion.md) | La pantalla como recorrido de charla (8 pasos) y la exploracion libre: rutas, datos reales de `indices_meta`, comparativa guardada por `comparar.py` |
| - | [09 · Glosario](09-glosario.md) | Cualquier termino que no conozcas |
| - | [10 · Python para devs de JS](10-python-para-devs-js.md) | Tabla JS <-> Python de lo que usa el repo (leela antes de abrir el codigo) |

Lectura de codigo, en este orden: `comun.py` -> `fase1/a_todo_en_el_prompt.py` -> `fase1/b_indice_local.py` -> `fase2/indexar.py` -> `fase2/buscar_vector.py` -> `fase2/buscar_lexico.py` -> `fase2/buscar_hibrido.py` -> `fase4/servidor_mcp.py` -> `comparar.py` -> `servidor.py` -> `web/index.html`.
Cada archivo empieza con un docstring (entra / sale / que problema resuelve).

## Ejercicios practicos
Requisitos: haber seguido el README (servidor en marcha, `ollama serve` activo) y tener los indices que pida cada ejercicio (`.venv/bin/python -m fase2.indexar 500` tarda ~10 s; el de 5000, ~1-2 min; o el boton **Indexar** de la UI).
Tras cada cambio de **Ajustes** pulsa **Guardar**. Al terminar, **Restaurar todo**.

### 1. Mira como falla el indice de palabras al crecer
1. Corpus **Demo**, N = **24**, pulsa el ejemplo *Sinonimo: "nalgas"*. Las 4 columnas con busqueda recuperan `e09` y citan `[e09]`.
2. Cambia a N = **500** (indexalo si hace falta) y repite.
- **Esperado:** las columnas **1B (indice a mano)** y **Palabras (FTS5)** ya **no** recuperan `e09` (mira sus listas de ids; suelen contestar NO ENCONTRADO). **Vector** e **Hibrido** si. Con 24 documentos todo cabe en 4 fragmentos y nadie falla: el problema solo aparece al crecer.

### 2. Una pregunta que solo las palabras aciertan, y otra que solo el vector acierta
Con N = 500:
- Palabras: *"que ejercicio trabaja el serrato?"*. **Esperado:** `e08` aparece en las listas de 1B, Palabras e Hibrido, **no** en la de Vector (el vector "difumina" la palabra rara).
- Vector: *"cada cuanto conviene aflojar el ritmo de entrenamiento para recuperarme?"* (la respuesta esta en `r05`, que habla de "descarga"). **Esperado:** `r05` aparece en Vector e Hibrido, **no** en 1B ni en Palabras (no comparten palabras con la pregunta).
- Inventa una tercera de cada tipo y compruebalo. Lee [04](04-busqueda-lexica-bm25-fts5.md) y [05](05-hibrido-rrf-candidatos.md) si quieres entender por que.

### 3. Una pregunta fuera de corpus
Pregunta *"por que el cielo es azul?"* (chip *Fuera de corpus*).
- **Esperado:** todas dicen **NO ENCONTRADO** (esa es la respuesta correcta); ninguna alucina. Los fragmentos que recuperan el vector y el hibrido son irrelevantes: siempre devuelve "los mas cercanos", aunque no se parezcan a nada.
- Ahora Ajustes -> **Umbral de similitud** = `0.4`, Guardar, y repite. **Esperado:** el Vector (y el Hibrido) recuperan **0 fragmentos** (`(nada)`): la mejor similitud con esta pregunta es ~0.33 y el umbral la descarta. Con *"nalgas"* el mismo umbral sigue devolviendo 4. Vuelve a 0 al terminar ([02](02-embeddings.md)).

### 4. Anade un documento y reindexa
1. Crea `vacaciones.txt` con: `Politica de vacaciones` (primera linea = titulo) y debajo `Cada empleado tiene 23 dias laborables de vacaciones al ano. Las solicitudes se hacen con 15 dias de antelacion en el portal Zafiro.`
2. Crea `teletrabajo.md` con `# Teletrabajo` y `Se puede trabajar desde casa tres dias por semana. Los martes y jueves son presenciales en la oficina de Valencia.`
3. Arrastralos a **Mis documentos**. Aparecen con "1 fragmentos" cada uno.
4. Corpus **Mis documentos**, pulsa **Indexar** (mira la barra: n/total fragmentos y segundos).
5. Pregunta *"cuantos dias de vacaciones tengo al ano?"*.
- **Esperado:** las 5 columnas responden "23 dias" citando `[vacaciones]`; 1A recibe "los 2 documentos".

### 5. Cambia TOP_K y mira que se pierde
Con los dos documentos del ejercicio 4, pregunta *"cuantos dias de vacaciones hay y cuantos dias se puede teletrabajar?"*.
- Con `top_k` = **1** (Ajustes): **esperado**, el modelo responde solo la mitad ("23 dias... NO ENCONTRADO" para el otro dato) y gasta menos tokens (~176).
- Con `top_k` = **4** (defecto): responde las dos cosas (~377 tokens). Mas fragmentos = mas tokens pero menos riesgo de dejar fuera algo necesario ([08](08-ajustes.md)).

### 6. Candidatos: el caso del pecho
Corpus Demo, N = 24, pregunta *"que ejercicio es mejor para pecho"*. Mira la columna **Hibrido**.
- Con `candidatos` = **20** (defecto): la fusion RRF incluye `e03` (Press de banca plano): `e09, r01, e03, e06`.
- Con `candidatos` = **4**: la fusion es `e09, r01, e08, n01`: `e03` **se queda fuera**.
- **Reflexion honesta:** aun con `e03` dentro, el modelo puede decir NO ENCONTRADO (la pregunta pide "el mejor"). Reformula a *"que ejercicio trabaja el pectoral mayor?"* y compara. Explicacion en [05](05-hibrido-rrf-candidatos.md).

### 7. Rompe el indice a proposito
1. Con N = 24 funcionando, Ajustes -> **Tamano de fragmento** = `100`, Guardar. **Esperado:** aparece **"Indice desactualizado: reindexa"**; las preguntas siguen funcionando con el indice viejo.
2. Pulsa **Reindexar**. **Esperado:** pasa de 37 a 102 fragmentos (la barra lo muestra) y el aviso desaparece.
3. Ahora cierra el servidor y borra `index/ragpro.sqlite`; relanzalo. **Esperado:** las columnas Vector, Palabras e Hibrido dicen **"Falta el indice de este corpus"** con boton *Indexar ahora*; **1A y 1B siguen funcionando** (no usan el .sqlite).
4. Restaura el tamano a 350 y reindexa.

### 8. La cuenta del RRF por codigo
Desde la raiz, con el venv:
```sh
.venv/bin/python -c "
from fase2.buscar_hibrido import fusionar_rrf
import comun
a = [1, 2, 3, 4, 5]; b = [6, 7, 8, 5]
for rrf in (1, 60): print(rrf, fusionar_rrf(a, b, dict(comun.AJUSTES, rrf=rrf, top_k=3)))"
```
- **Esperado:** `1 [1, 6, 5]` y `60 [5, 1, 6]`. Con `rrf` bajo gana quien es **primero** en una lista (1 y 6); con `rrf` alto gana quien aparece en **las dos** (el 5, aunque este abajo en ambas). Calcula a mano `1/(60+5) + 1/(60+4)` para el 5 y comprueba que es 0.0310 ([05](05-hibrido-rrf-candidatos.md)).

### 9. Lanza RLM con N = 5000 y lee la traza
1. Corpus **Demo**, N = **5000**, marca **Incluir 3 · RLM** y pregunta *"que ejercicio trabaja el serrato?"*. Con N grande la columna RLM no arranca sola: lee el aviso y pulsa **Lanzar RLM**.
2. Mientras tarda, piensa: el corpus son ~360.000 tokens y el modelo raiz **nunca los ve**. Cuando termine, abre **Ver flujo de esta fase** en la columna RLM y pulsa cada iteracion.
- **Esperado:** una traza de varias iteraciones: primero `len(contexto)` y `contexto[:N]`; luego una busqueda con `re` (por ejemplo, el termino "serrato"); a veces `llm_query` sobre un trozo; y al final `final("... [e08]")`. Compara los tokens totales con 1A (que con N = 5000 ni cabe) y con el hibrido (~450 tokens): lee [12](12-rlm.md) para interpretarlo con honestidad.
- Baja **Maximo de iteraciones** a 2 en Ajustes y repite: veras el aviso de topes agotados y la respuesta forzada.

### Comprobacion rapida de que todo sigue sano
`sh scripts/check.sh` (entorno) y `.venv/bin/python scripts/smoke.py` (20 pruebas offline, incluido el bucle RLM con un LLM falso y el registro de los tools MCP; no gasta tokens).
