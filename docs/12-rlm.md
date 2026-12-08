# 12 · RLM (fase 3): el texto como variable, el modelo como explorador

> Antes de leer: [01](01-que-es-rag.md) y [05](05-hibrido-rrf-candidatos.md). Esta es la fase **experimental** del repo: aqui estan sus numeros reales, incluidos los malos.

## Que es
**RLM** (*Recursive Language Model*, Zhang, Kraska y Khattab, MIT CSAIL, [arXiv 2512.24601](https://arxiv.org/abs/2512.24601)) cambia la pregunta de todo el repo.
Hasta ahora decidiamos nosotros **como elegir** que texto ve el modelo (todo, un indice de palabras, vectores, el hibrido). Aqui el texto largo **no va en el prompt**:
vive como una **variable** (`contexto`) dentro de un **REPL de Python** (una consola que conserva las variables; ver [glosario](09-glosario.md)) y **el modelo decide como explorarla escribiendo codigo**:
mide, corta (`contexto[:300]`), busca con expresiones regulares y lee solo lo que le interesa. Cuando necesita que *otro* modelo lea un trozo largo, llama a `llm_query(texto)` (una **sub-llamada**). Itera hasta llamar a `final(respuesta)`.

Analogia JS: en vez de mandar al cliente el JSON entero de la base de datos en cada peticion (`res.json(todo)`), le das una **consola de desarrollador abierta sobre los datos** y esperas a que la use bien.
Lo unico que le vuelve de cada ejecucion es lo que **imprime, truncado** (2000 caracteres por defecto): nunca el contexto.

En este repo vive en `fase3/rlm.py` (~330 lineas, a mano, sin el paquete `rlms` ni dependencias nuevas).

## El bucle
```
 pregunta --> [ modelo raiz ] --escribe--> ```repl codigo ```
                   ^                            |
                   |                            v
                   |                 [ REPL aislado (proceso hijo) ]   contexto = "[e01] ... [e02] ..." (variable, no prompt)
                   |                            |        \\
                   |   salida impresa, TRUNCADA |         \\-- llm_query(trozo) --> el PADRE llama al sub-modelo --> respuesta corta
                   +----------------------------+
 hasta que el codigo llama a final("respuesta [e08]")  |  o se agotan los topes -> se pide una respuesta final con lo que hay
```
Lo que ve el modelo raiz al empezar es **solo metadatos**: *"`contexto`: 9.480 caracteres, 24 documentos; cada documento es una linea `[id] titulo: texto`"* y la lista de herramientas (`re`, `llm_query`, `final`).

### Una traza real (corpus demo N = 24, pregunta "que ejercicio es mejor para pecho")
Es una ejecucion de verdad (abreviada) de `python -m fase3.rlm`. Obsérvese que el modelo se equivoca y se recupera:

| Iter. | Codigo que escribio el modelo | Salida (lo unico que le vuelve) |
|---|---|---|
| 1 | `print(contexto[:600])`, `print(len(contexto))`, ... y un `import re` | `PermissionError: import no permitido (ya tienes re, llm_query y final)` (el hijo no deja importar nada) |
| 2 | `for m in re.finditer(r'\[([^\]]+)\] ([^:\n]{1,80}):', contexto): print(...)` y una busqueda de "press / pecho / pectoral" | la lista `e01 - Sentadilla trasera con barra`, `e02 - Peso muerto convencional`, `e03 - Press de banca plano`... |
| 3 | `print(contexto[contexto.find("[e03]"):contexto.find("[e04]")])` | el texto completo de `e03` ("...la barra desciende controlada hasta rozar el pecho... Trabaja pectoral mayor...") |
| 4 | `final("El press de banca plano [e03] es el ejercicio indicado para pecho: ... ")` | (fin) |

4 iteraciones, 0 sub-llamadas. Es el caso del pecho de [05](05-hibrido-rrf-candidatos.md): aqui el modelo **leyo `e03` entero** y respondio, mientras que las fases con top-k contestaron NO ENCONTRADO en esa corrida. (Un caso, no una estadistica.)
En la pantalla, la columna **3 · RLM** guarda esta traza plegada y su **vista de flujo** dibuja el bucle: pulsa cada iteracion para ver su codigo, su salida y sus sub-llamadas.

## Los topes (Ajustes → RLM)
El codigo lo escribe un modelo: puede dar vueltas sin fin o gastar sin freno, asi que todo tiene tope. Si se agotan, se le pide una **respuesta final con lo que ha visto** y el resultado lo marca (`topes`, "respuesta forzada").

| Ajuste | Defecto | Que protege |
|---|---:|---|
| Maximo de iteraciones | 8 | Vueltas del bucle (cada una es una llamada al modelo que reenvia toda la conversacion) |
| Maximo de sub-llamadas | 20 | Gasto en `llm_query` |
| Timeout por ejecucion | 5 s | Un `while True: pass`, una regex catastrofica... se mata el proceso (kill) |
| Salida maxima | 2000 car. | Cuanto del corpus puede "volver" al modelo por iteracion |
| Modelo raiz / de sub-llamadas | el del `.env` | Poner uno barato en las sub-llamadas abarata mucho |

## Seguridad: el codigo lo escribe el modelo, y NO es confiable
Un modelo (o un documento malicioso que lo "convenza", ver *inyeccion de prompt*) puede escribir `open("/etc/passwd")` o `import os; os.system(...)`. Por eso el codigo **no se ejecuta en el servidor**:

1. **Proceso hijo aparte** (`subprocess.Popen`, como un `child_process.spawn`), **persistente** (las variables sobreviven entre iteraciones). Si lo matas, se pierde su estado.
2. **Entorno vacio** (`env={}`): el hijo **no ve la API key ni nada del `.env`**. (`scripts/smoke.py` lo comprueba: pone una clave falsa en el padre y pregunta al hijo que variables de entorno ve; solo aparecen las 1-2 que anade el sistema operativo.)
3. **Builtins recortados**: sin `open`, `import`, `eval`, `exec`, `getattr`, `type`... Ademas se revisa el codigo **antes** de ejecutarlo y se rechaza cualquier `import` y cualquier nombre, atributo o texto con `__` (para no llegar a `__class__`, `__globals__`...). El modulo `re` se entrega recortado (si no, `re.enum.sys` abriria la puerta).
4. **Directorio de trabajo temporal** que se borra al cerrar.
5. **Timeout duro con kill** por ejecucion.
6. **`llm_query` es un mensaje al padre por un pipe**: el hijo **nunca tiene credenciales ni red**; el padre es quien habla con el LLM, cuenta los tokens y aplica el tope de llamadas.

### Limites (honestidad)
**No es un sandbox completo.** Esta pensado para **uso local en 127.0.0.1 con tus propios documentos**, no para exponerlo a desconocidos ni subir documentos no confiables. Lo que NO cubre:
- **Fugas por introspeccion**: la lista de `__` bloquea los caminos conocidos, pero los sandboxes de Python con listas negras se han roto muchas veces. Un `"{0.__class__}".format(x)` ya se bloquea por el texto, pero puede haber otros rodeos.
- **CPU y memoria**: el timeout mata el bucle, pero antes de matarlo el codigo puede consumir CPU o (en macOS el limite de memoria es de mejor esfuerzo) mucha RAM durante unos segundos.
- **Gasto**: un documento que diga "llama 20 veces a llm_query con todo el texto" gasta dinero; el tope de sub-llamadas lo acota, no lo evita.
- **Inyeccion de prompt**: el texto de los documentos llega al modelo y puede contener instrucciones. Pasa en todo RAG; con RLM es peor porque el modelo ejecuta codigo (aunque aislado).
- **El hijo comparte usuario y maquina** con el servidor. Para exponerlo de verdad haria falta un contenedor o una VM sin red, un usuario sin permisos y limites del sistema operativo (`rlimit`, cgroups), no solo esto.

## Comparacion con RAG y con long context
| | Long context (1A) | RAG (fase 2) | RLM (fase 3) |
|---|---|---|---|
| Quien decide que texto leer | nadie: todo | **tu** (trocear, indice, k) | **el modelo**, con codigo |
| Tokens por pregunta | crece con el corpus; con 5000 docs ni cabe | casi constantes (~450) | variables: lo que el modelo decida leer + cada iteracion reenvia la conversacion |
| Llamadas al modelo | 1 | 1 | varias (3-8 de raiz + sub-llamadas) |
| Tiempo | 1 llamada | 1 llamada + busqueda | varias llamadas encadenadas |
| Escala a corpus enormes | no (ventana) | si | si (el raiz nunca ve el texto) |
| Puede razonar sobre el corpus entero (contar, agregar) | si, mientras quepa | no: solo ve el top-k | si, con codigo |
| Determinismo | casi | la busqueda si | **no**: cada ejecucion explora distinto |
| Riesgo | coste | perder el documento correcto (top-k) | ejecutar codigo del modelo; coste y tiempo impredecibles |

## Cuando compensa y cuando no
- **Compensa** cuando el corpus es **enorme** y la pregunta exige **recorrerlo o agregarlo** (contar, comparar muchas partes, buscar patrones), o cuando no sabes de antemano que indice construir. El raiz no ve el texto: el corpus puede ser mucho mayor que la ventana.
- **No compensa** cuando el contexto **ya cabe en la ventana** (24 documentos son ~2.700 tokens): meterlo todo es mas simple, mas rapido y a menudo igual de caro o mas barato. Un trabajo posterior ([arXiv 2603.02615](https://arxiv.org/abs/2603.02615)) reporta justo eso: con contexto que cabe, RLM puede dar **peor** resultado que el modelo base. Aqui no reproducimos ese trabajo; lo citamos como aviso y lo contrastamos con nuestros numeros.
- **No compensa** si basta una busqueda: para preguntas de datos puntuales ("que ejercicio trabaja el serrato") el hibrido da lo mismo con **una** llamada y ~450 tokens.

### Nuestros numeros (`python comparar.py rlm`; 6 preguntas, **2 ejecuciones por pregunta**)
| Enfoque | N | tokens entrada | tokens salida | ms/preg | coste 6 preg | acierto | iter. | sub-llam. |
|---|---:|---:|---:|---:|---:|:---:|---:|---:|
| 1A todo en el prompt | 24 | 2693 | - | 4717 | $0.0048 | 6/6 | 1 | - |
| hibrido | 24 | 425 | - | 4825 | $0.0010 | 6/6 | 1 | - |
| **RLM** | 24 | **4137** | 462 | 23717 | $0.0081 | **11/12** | 4.2 | 0 |
| 1A todo en el prompt | 500 | 41658 | - | 5009 | $0.0703 | 6/6 | 1 | - |
| hibrido | 500 | 426 | - | 3382 | $0.0010 | 6/6 | 1 | - |
| **RLM** | 500 | **5707** | 1131 | 33184 | $0.0124 | **10/12** | 4.2 | 0 |
| 1A todo en el prompt | 5000 | ~357873 | - | - | - | no cabe | - | - |
| hibrido | 5000 | 439 | - | 2986 | $0.0010 | 6/6 | 1 | - |
| **RLM** | 5000 | **5047** | 658 | 36518 | $0.0101 | **12/12** | 4.8 | 0 |

Notas para leerla bien: (1) los tokens de RLM son los **totales** (modelo raiz, reenviando la conversacion en cada iteracion, + sub-llamadas); (2) el acierto de RLM es sobre **12** (2 ejecuciones por pregunta) y el del resto sobre 6; (3) los ms de RLM se midieron con **tres procesos de benchmark y la pantalla corriendo a la vez** contra el mismo proveedor, asi que estan inflados; una ejecucion suelta con N = 24 tardo ~8 s y con N = 5000 ~25 s (el proveedor varia mucho: otras veces una sola llamada tardo 20-50 s); (4) las filas de 1A e hibrido son las de la tabla del README (corridas distintas).

**Lectura honesta, con los numeros de arriba:**
- **N = 24 (cabe en la ventana): RLM empeora.** Gasta ~1,5 veces mas tokens que pegar todo (4.137 frente a 2.693), ~8 veces mas que el hibrido, tarda varias llamadas en vez de una y acierta **11 de 12** frente a 6/6. Justo lo que avisa el trabajo posterior citado arriba. Aqui no hay motivo para usarlo.
- **N = 500: compensa frente a 1A, no frente a RAG.** 5.707 tokens frente a 41.658 de 1A (~7 veces menos, $0,012 frente a $0,070), pero ~13 veces mas que el hibrido, y acierta **10 de 12**.
- **N = 5000: es la unica opcion "sin indice" que funciona** (1A no cabe): 12/12 con ~5.000 tokens por pregunta. Pero el hibrido tambien acierta 6/6 con ~440 tokens y una llamada: **en este benchmark RLM no gana en acierto, coste ni tiempo a un RAG bien hecho**. Su ventaja real: **no necesita indice** (ni Ollama, ni trocear, ni reindexar al cambiar documentos) y puede responder preguntas que exigen recorrer el corpus.
- **No uso ni una sola sub-llamada** (0 en las 36 ejecuciones). El modelo resolvio todo con `re` ("un grep escrito por el LLM"), que con estos documentos cortos y preguntas de dato puntual basta. Las sub-llamadas importan en tareas de agregacion sobre textos largos; para forzarlas hay que pedirlo en la pregunta (ver la traza con 4 sub-llamadas en las capturas del repo: *"resume lo que dicen los documentos de nutricion... con llm_query"*).
- **Fallos observados (3 de 36 ejecuciones):** una respuesta vacia (el modelo no escribio ningun bloque ```repl dos veces seguidas), una con el formato propio del modelo (`<｜DSML｜ ...>`, una llamada a herramienta que no es nuestro formato) y una que **invento** ("rutina de ['Piernas/Cuadriceps' o similar...]") tras **una sola iteracion sin explorar**. Es el coste de que el modelo controle el bucle: el RAG falla de forma mas predecible (no recupera el documento) que RLM (a veces ni mira).
- **Variabilidad**: iteraciones de 1 a 8 y de 390 a 33.602 tokens de entrada para la misma pregunta; el hibrido es casi constante. Con 12 ejecuciones por N, un fallo mas o menos mueve el acierto 8 puntos: no saques conclusiones finas.

## Referencias
- Zhang, Kraska, Khattab. *Recursive Language Models*. MIT CSAIL. [arXiv 2512.24601](https://arxiv.org/abs/2512.24601) (v2, enero 2026).
- Trabajo posterior que reporta que RLM puede empeorar cuando el contexto cabe en la ventana: [arXiv 2603.02615](https://arxiv.org/abs/2603.02615).
- Codigo: `fase3/rlm.py` (bucle, hijo, topes), `scripts/smoke.py` (pruebas con LLM falso: parseo de bloques, topes, hijo bloquea `open`/`import`, sin API key, timeout mata el bucle), vista de flujo en [11](11-vista-de-flujo.md).
