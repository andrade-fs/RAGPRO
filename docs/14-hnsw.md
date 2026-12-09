# 14 · HNSW: fuerza bruta frente a un indice aproximado

> Antes de leer: [02](02-embeddings.md) y [06](06-el-sqlite-por-dentro.md). Esta guia explica `fase2/buscar_vector_hnsw.py`, la unica parte del repo con una dependencia extra (`vectorlite-py` + `apsw`), y por que a N <= 5000 **no hace falta**.

## Que es HNSW
**Fuerza bruta** (lo que hace `sqlite-vec`): compara la pregunta con *todos* los vectores y se queda con los k mas cercanos. Siempre acierta, pero el coste crece lineal con N.

**HNSW** (Hierarchical Navigable Small World) construye un **grafo por capas**: la capa de arriba tiene pocos nodos y saltos largos; cada capa de abajo tiene mas nodos y saltos mas cortos; la de abajo del todo los tiene todos. Buscar es **bajar**: empiezas arriba, saltas al vecino mas cercano a la pregunta, y al no poder mejorar bajas una capa y sigues, hasta la ultima. Solo visitas una fraccion de los vectores (coste casi logaritmico), pero es **aproximado**: puedes quedarte en un minimo local y perder algun vecino real.

## Que medimos (mismos vectores bge-m3, 1024 dim, mismas 6 preguntas)
Solo el paso de busqueda (la pregunta ya vectorizada), mediana de 20 repeticiones, media de las 6 preguntas; `python comparar.py hnsw`. Parametros: M = 16, ef_construction = 200, ef_search = 50.

| N | vectores | fuerza bruta | HNSW | top-k igual | acierto bruta / HNSW |
|---|---|---|---|---|---|
| 24 | 37 | 0,44 ms | 0,010 ms | 6/6 | 6/6 / 6/6 |
| 500 | 518 | 0,48 ms | 0,031 ms | 6/6 | 5/6 / 5/6 |
| 5000 | 5.064 | 2,80 ms | 0,070 ms | 4/6 | 4/6 / 2/6 |

(Medido en un MacBook Apple Silicon; los numeros cambian con la maquina, la proporcion no tanto.)

## Por que NO hace falta en esta demo
HNSW es 15-40 veces mas rapido, pero la diferencia absoluta a N = 5000 es **~2,7 ms**. Una pregunta entera tarda segundos, casi todo en la llamada al LLM y en vectorizar la pregunta en Ollama. Ganar 2,7 ms en un flujo de segundos no se nota, y a cambio HNSW trae: una dependencia mas, un indice extra en disco que hay que reconstruir al reindexar, y **perder vecinos** (arriba, a N = 5000 con ef_search = 50 se pierde el mejor resultado en 2 de 6 preguntas).

## Cuando SI compensa
Con **millones de vectores** la fuerza bruta se cuenta en cientos de ms o segundos por pregunta (y en memoria: 1M x 1024 x 4 bytes = 4 GB). Ahi HNSW mantiene la busqueda en ms y vale la pena el pequeno error. Regla practica: decenas de miles, empieza a plantearse; cientos de miles o mas, casi seguro; hasta unos pocos miles, fuerza bruta.

## Los parametros que tocamos
| Parametro | Valor | Que cambia |
|---|---|---|
| `M` | 16 | Vecinos por nodo del grafo: mas M = mas precision y mas memoria/disco. |
| `ef_construction` | 200 | Cuantos candidatos explora al **insertar** cada vector: mas = grafo mejor, construccion mas lenta. |
| `ef_search` | 50 | Cuantos candidatos explora al **buscar**: mas = mas acierto, mas lento. Es el mando que se puede cambiar sin reconstruir. |

Efecto real de `ef_search` aqui (6 preguntas, k = 4; "igual" = top-k identico a fuerza bruta):

| ef_search | N = 500: igual / ms | N = 5000: igual / ms |
|---|---|---|
| 10 | 3/6 / 0,017 | 2/6 / 0,029 |
| 50 | 6/6 / 0,041 | 4/6 / 0,059 |
| 200 | 6/6 / 0,060 | 6/6 / 0,147 |
| 500 | 6/6 / 0,063 | 6/6 / 0,252 |

Con ef_search = 200 recupera todo a N = 5000 y sigue ~17 veces mas rapido que la fuerza bruta: el acierto se compra con ms.

## Que significa cada parametro (analogia de carreteras) y cuanto cuesta
Imagina cada vector como una **ciudad** en un mapa de significado (los documentos parecidos quedan cerca) y el grafo HNSW como la **red de carreteras** entre ciudades. La vista "Como navega HNSW" repite estos tres recuadros junto a los sliders.

| Parametro | Analogia | Subirlo | Bajarlo | Coste real |
|---|---|---|---|---|
| `M` | Carreteras que salen de cada ciudad (vecinos por nodo) | Cada ciudad tiene buenas salidas directas: hacen falta menos capas y se pierde menos el vecino real | Menos carreteras: mas capas para compensar y mas riesgo de perderlo | Mas memoria (mas aristas) y construccion algo mas lenta |
| `ef_construction` | Ciudades que valora el ingeniero antes de decidir las conexiones, **una vez**, al construir | Mejor grafo para siempre: todas las busquedas futuras se benefician | Grafo mal tejido para siempre; nadie lo corrige despues | Solo tiempo de **construccion** (una vez) |
| `ef_search` | Alternativas que miras **tu**, en cada pregunta, antes de decidir el camino | Mas fiable, mas lento esa pregunta | Mas rapido, mas riesgo de fallo | Solo tiempo de **busqueda** (cada pregunta). Es el unico que se cambia sin reconstruir |

**Medido** con `python scripts/medir_hnsw.py` (corpus Demo N = 5000: 5.064 vectores de 1024 dim, datos crudos 20,7 MB; vectorlite; el minimo de 2 construcciones):

| M (ef_construction = 200) | construccion | tamano del `.hnsw` |
|---|---|---|
| 4 | 0,38 s | 21,0 MB |
| 8 | 0,50 s | 21,2 MB |
| 16 | 0,69 s | 21,5 MB |
| 32 | 0,73 s | 22,1 MB |
| 64 | 0,74 s | 23,4 MB |

Lectura: los **vectores** son casi todo el tamano (20,7 MB); el grafo anade 0,3 a 2,7 MB segun M. Con M = 16 el coste en memoria es pequeno; seria grande con millones de vectores y M alto.

| ef_construction (M = 16) | construccion |
|---|---|
| 20 | 0,11 s |
| 100 | 0,40 s |
| 200 | 0,70 s |
| 400 | 1,14 s |

| ef_search (indice M = 16, ef_construction = 200) | ms por busqueda |
|---|---|
| 10 | 0,04 |
| 50 | 0,08 |
| 100 | 0,11 |
| 200 | 0,14 |
| 500 | 0,24 |

Los ms son de una tanda distinta a la de la tabla anterior de `ef_search` (alli 0,06 con 50 y 0,15 con 200; una tercera tanda dio 0,16 con 50): varian con la carga de la maquina, asi que cuenta la **tendencia** (mas ef_search = mas ms, de forma suave), no el decimal.

**Que NO esta medido (explicacion conceptual):** que `ef_construction` no cambia el tamano del indice ni la busqueda, y que `ef_search` no cambia ni la construccion ni la memoria. Es como esta disenado el algoritmo, pero no se comprobo con numeros aqui.

## El control de ef_search en el frontal
El panel "Fuerza bruta vs HNSW" lleva un slider (y una casilla numerica) de `ef_search`. Arranca en **50**, para que al cargar se vea el fallo a N = 5000. Al subirlo (por ejemplo a 200) se relanza **solo la busqueda** con ese valor: cambian los ms de HNSW y el veredicto pasa de "El top-k DIFIERE" a "Mismo top-k". El valor viaja en la peticion a `/api/vector_hnsw` (`ef_search`, entre 1 y 2000); no se guarda en `ajustes.json` y no reconstruye el indice, porque `ef_search` solo afecta a la busqueda. Prueba con N = 5000 y la pregunta de "nalgas": con 50 se pierde `e09` (el top-1 real); con 200 vuelve.

## Ver como navega HNSW: simulacion, NO motor real
El boton **Ver como navega HNSW (simulacion didactica)** del panel abre una pantalla con las capas (autopista, calle, callejon), el nodo donde aterriza la busqueda en cada capa y por que (el vecino mas cercano a la pregunta), el camino completo y tres controles: M, ef_construction y ef_search. Al moverlos se vuelve a construir el grafo y a lanzar la consulta.

**Que es real y que no (importante):**
- **Simulacion** (`fase2/simulacion_hnsw.py`, Python puro, ~100 lineas): una implementacion propia del algoritmo con los mismos 37 vectores del corpus Demo N=24 y la pregunta que hiciste. De ahi salen las capas, el camino y el recuento de distancias. **No responde preguntas** y no es bit a bit el grafo de hnswlib (otro azar, otros desempates).
- **Por que no se dibuja el recorrido real:** se comprobo que `vectorlite-py` no lo expone. La extension solo ofrece `knn_search`, `knn_param`, `vector_distance`, `vector_to_json` y `vector_from_json`: ni modo debug ni contadores ni capas, y la tabla virtual no tiene columnas ocultas aparte de `distance`.
- **Real:** el recuadro verde "Motor real (vectorlite)" de la misma pantalla: ms y top-k de vectorlite para esa pregunta, con el `ef_search` que elijas. El motor real mantiene M = 16 y ef_construction = 200 (el indice ya esta construido), asi que de los tres controles solo `ef_search` cambia su resultado.

**Que se aprende:** con M = 16 el grafo tiene 1-2 capas y la capa 0 enlaza casi todo con todo (se calculan ~39 distancias frente a 37 de la fuerza bruta: aqui HNSW no ahorra nada, como dice la tabla de arriba). Con M = 2-4 salen 3-6 capas y se ve el descenso. Con ef_search = 1 la simulacion puede quedarse en un minimo local y devolver un top-k distinto del exacto.

## Donde esta en el codigo
- `fase2/buscar_vector_hnsw.py`: construye `index/hnsw/<clave>.hnsw` (p. ej. `demo5000.hnsw`) leyendo los vectores que ya estan en `<clave>_vec` (no se toca esa tabla ni el flujo de fuerza bruta). vectorlite no puede guardar el grafo dentro de SQLite, por eso es el unico dato fuera de `index/ragpro.sqlite`; es derivado (se puede borrar). Se reconstruye si falta o si se reindexo la clave (`indices_meta.hnsw_de` != `indexado_en`).
- Frontal: la columna de vectores muestra "Fuerza bruta vs HNSW" con los ms de cada una y si el top-k coincide.
- `python comparar.py hnsw`: la tabla de arriba, sin llamar al LLM.
