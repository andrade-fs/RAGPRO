# 17 · El guion paso a paso (y la exploracion libre)

> Antes de leer: [11](11-vista-de-flujo.md) (la vista de flujo) y [07](07-medir-y-evaluar.md) (que mide `comparar.py`). Guia corta: que es el guion, como se navega y de donde sale cada dato.

## Dos modos, la misma pantalla
- **Exploracion libre** (la de siempre, **por defecto**): formulario, seis columnas, comparativa, demo 3 y documentos. Es lo que ves al abrir `http://127.0.0.1:8765/`.
- **Guion paso a paso**: un recorrido pensado para contarlo en una charla. Se entra con el boton **Guion paso a paso** de la cabecera. No hay paneles nuevos: cada paso muestra, de los bloques que ya existen, solo los suyos (con una clase CSS `fuera-guion`) y les pone encima el porque y los datos reales y debajo la comparativa. Lo que preguntes en un modo sigue ahi en el otro.

Se puede saltar a cualquier paso (el stepper es clicable, o las flechas ← → del teclado) y no se bloquea nada.

## Rutas (location.hash)
| Hash | Pantalla |
|---|---|
| (vacio) o `#libre` | exploracion libre |
| `#guion` | paso 0 (inicio) |
| `#paso=N` | paso N (1 a 7) |

## Los pasos
| # | Pregunta que responde | Se ve | Comparativa de `comparar.py` |
|---|---|---|---|
| 0 | Que datos hay | selector de corpus + todos los indices | no |
| 1 | Por que no basta con meter todo en el prompt | 1A, 1B, hibrido | a, b, e (N = 24/500/5000) |
| 2 | Vector vs palabras vs hibrido | vectores, palabras, hibrido | c, d, e (demo y demo2) |
| 3 | Por que HNSW | columna vectores + panel HNSW | fuerza bruta vs HNSW |
| 4 | Que pasa si el LLM itera (RLM) | RLM + hibrido | f y e (demo y demo2) |
| 5 | MCP en las dos direcciones | pestanas servidor (fase 4) / cliente (demo 3) | no (se compara con/sin RAG) |
| 6 | Con mis propios documentos | Mis documentos + indexar | no |
| 7 | Que metodo elijo | comparativa en vivo | todo |

Cada paso tiene **Ver vista tecnica completa →**: abre la exploracion libre desplazada al panel de ese paso (con un parpadeo) y una cinta **Volver al guion**.

## Conversacion y vistas incrustadas (pasos 1 a 4)
En los pasos 1, 2 y 4 el guion pinta un **hilo de conversacion**: tu pregunta y, debajo, **una burbuja de respuesta por metodo del paso**, una al lado de otra (lo que se ensena es que la misma pregunta da respuestas distintas segun el metodo). La caja de pregunta (los mismos nodos de la exploracion libre) se mueve debajo del hilo; las columnas con todo el detalle quedan plegadas tras **Ver el detalle de cada metodo**. El hilo guarda lo que ya devuelve la API, no hay logica de busqueda nueva.
Ademas se **incrustan, en el propio paso**, las mismas secciones que en exploracion libre son pantallas completas: el **flujo de la fase** (pasos 1, 2 y 4, con las pestanas de las fases del paso) y la **simulacion de navegacion por capas de HNSW** (paso 3, junto al panel real fuerza bruta vs HNSW). Se mueven de sitio (`position: static` con la clase `incrustado`) y vuelven a ser overlays al salir; solo cabe una instancia de cada una, que es lo que un paso necesita.
Los pasos 0, 5, 6 y 7 siguen como estaban (sin hilo ni vistas incrustadas).

## De donde salen los datos (nada esta escrito a mano salvo los textos)
- **Datos reales** del paso: `GET /api/indices` = todas las filas de la tabla `indices_meta` de `index/ragpro.sqlite` (la funcion `leer_fichas()` de `fase2/indexar.py`, la misma que usa el servidor MCP en `listar_fuentes`). Muestra fuente, fragmentos, modelo, dimension, segundos y fecha; en el paso 3, ademas si el grafo HNSW esta al dia (`hnsw_de == indexado_en`).
- **Compara**: `GET /api/comparativa` lee `runs/comparar_demo.json` y `runs/comparar_demo2.json`, que escribe `comparar.py` al terminar (cada fila con su fecha; una ejecucion parcial como `comparar.py hnsw` o `comparar.py rlm` solo sustituye sus filas). Es una medicion **offline**, no la respuesta a tu pregunta; si el archivo no existe la pantalla dice que comando ejecutar. `runs/comparar_demo.json` y `runs/comparar_demo2.json` **se versionan como snapshot de ejemplo** (una corrida real, para que un clon nuevo ya vea datos en *Compara* sin gastar tokens); `comparar.py` los regenera cuando quieras medir en tu maquina. El resto de `runs/` (trazas del RLM) sigue ignorado.

## Como anadir o cambiar un paso
Un objeto en el array `PASOS` del ultimo `<script>` de `web/index.html`: `titulo`, `pq` (el porque), `bloques` (ids de los bloques existentes), `cols` (columnas), `datos`, `comp` (filas de `comparar.py`) y `tecnica` (a donde lleva el enlace).
