# 07 · Medir y evaluar: que mide `comparar.py` y hasta donde se puede fiar

> Antes de leer: [01](01-que-es-rag.md) y [05](05-hibrido-rrf-candidatos.md).

## Que hace `comparar.py`
Para cada N de {24, 500, 5000} documentos y cada uno de los 5 enfoques, lanza las **mismas 6 preguntas** y apunta: tokens de entrada, milisegundos, coste y **acierto**. Al final imprime una tabla.
Se ejecuta con `.venv/bin/python comparar.py`; tarda **~5 minutos la primera vez** (indexa 24 + 500 + 5000 documentos con Ollama y hace ~80 llamadas al LLM; las siguientes reutilizan `index/`).

Las 6 preguntas (tres con sinonimo o parafrasis, tres con termino exacto), cada una con el id del documento que **debe citar**:

| Pregunta | Debe citar | Tipo |
|---|---|---|
| "que levantamiento con barra sirve para desarrollar las nalgas?" | e09 | sinonimo |
| "cada cuanto conviene aflojar el ritmo de entrenamiento para recuperarme?" | r05 | parafrasis |
| "me duelen los musculos dos dias despues de entrenar, es normal?" | n06 | parafrasis |
| "que bloque combina swings con kettlebell y burpees?" | r04 | termino exacto |
| "que ejercicio trabaja el serrato?" | e08 | termino exacto |
| "que rutina usa sentadilla goblet?" | r01 | termino exacto |

**Acierto** = el texto de la respuesta del modelo **contiene** el id esperado (`esperado in r["texto"]`): como el prompt del sistema pide citar ids entre corchetes, citar `[e09]` cuenta como acertar.

## Como se genera el relleno sintetico (`cargar_corpus(n)` en `comun.py`)
Solo hay 24 documentos reales (`data/actividades.json`). Para ver como escala cada enfoque con 500 o 5000 hacen falta mas, asi que se **inventan** documentos con una receta fija:

1. Se juntan las frases de los documentos reales **que no son clave** ni hablan de los temas de las preguntas (se descartan las que contienen "glute", "dolor", "recuper", "kettlebell", "burpee", "serrato", "goblet", "volumen", "descarga").
2. Cada documento nuevo (`x0000`, `x0001`, ...) es **3 frases elegidas al azar** de ese conjunto, con un titulo "Nota N sobre <titulo de un documento real>".
3. El azar usa **semilla fija (42)**: sale siempre lo mismo, y el corpus de 500 es el principio del de 5000 (lo comprueba `scripts/smoke.py`).

Un documento de relleno real (`x0000`):
```
titulo: Nota 0 sobre remo con mancuerna a una mano
texto:  Tres a cinco series de cinco a ocho repeticiones. Se ajusta la velocidad, no la inclinacion, para mantener el gesto de carrera. Tres series de diez pasos por pierna.
```
Suena a entrenamiento pero no tiene sentido (mezcla remo con "gesto de carrera"): es **ruido plausible**. Su funcion es competir con los documentos reales.

## Mirar solo la recuperacion (sin LLM): una tabla determinista
La tabla de `comparar.py` mezcla busqueda y modelo. Si solo preguntas "el documento correcto, entra en los 4 fragmentos que recibe el modelo?" (sin llamar al LLM) el resultado **no cambia entre corridas**. Medido con los indices de este repo (1 = lo recupera, 0 = no):

| Pregunta (debe recuperar) | N | 1B a mano | Vector | Palabras | Hibrido |
|---|---:|:---:|:---:|:---:|:---:|
| "...desarrollar las nalgas?" (e09) | 24 | 1 | 1 | 1 | 1 |
| idem | 500 y 5000 | **0** | 1 | **0** | 1 |
| "cada cuanto conviene aflojar el ritmo..." (r05) | 500 y 5000 | **0** | 1 | **0** | 1 |
| "que ejercicio trabaja el serrato?" (e08) | 500 y 5000 | 1 | **0** | 1 | 1 |
| "que rutina usa sentadilla goblet?" (r01) | 5000 | 1 | **0** | 1 | 1 |
| las otras 3 preguntas | todos | 1 | 1 | 1 | 1 |

Con 24 documentos todo cabe en 4 fragmentos y todos aciertan; al crecer el corpus, los de palabras fallan con sinonimos y el vector con terminos exactos, y el hibrido recupera siempre. Es el mismo patron que la tabla de `comparar.py`, pero sin el ruido del LLM.

## Limites de la prueba (leer antes de sacar conclusiones)
- **Son solo 6 preguntas.** Un acierto mas o menos es un 17 % de cambio. No es un benchmark; es una demo para *ver* por que hacen falta las dos busquedas.
- **El acierto varia ±1 entre corridas**: la busqueda es determinista, pero el LLM no, y el criterio ("cita el id") es simple: puede citar el id correcto con una respuesta mala, o responder bien sin citarlo.
- **El relleno esta disenado a mano.** Con un relleno que repitiera los temas de las preguntas el hibrido tambien baja (una version anterior daba 4/6). Los resultados dependen de ese diseno.
- **Los ms son sobre todo la llamada al LLM** (~2-5 s), no la busqueda (milisegundos). Comparar ms entre fases es ruido: por eso la UI solo marca "mas rapida" si la diferencia supera el 10 %.
- **El caso del pecho** ("que ejercicio es mejor para pecho") no esta entre las 6 preguntas y destapo el problema de `candidatos` ([05](05-hibrido-rrf-candidatos.md)); arreglarlo no cambio la tabla. Una prueba que no detecta un fallo real es una prueba corta, no una prueba falsa.
- Los embeddings y el relleno son gratis; el coste mostrado es solo el del LLM (tarifa 0,28 / 0,42 USD por millon de tokens de entrada / salida, en `comun.py`).

## Tu propia evaluacion
Cuando anadas documentos ([README del indice](README.md), ejercicio 4), define **preguntas con respuesta conocida** antes de tocar nada y repite: sin ese punto fijo no sabes si un cambio (fragmento, top_k...) mejora o empeora. Es la unica manera de no enganarte.
Siguiente: [08 · Ajustes](08-ajustes.md).
