# 05 · Hibrido: RRF con la cuenta a mano, candidatos vs top_k, y el caso del pecho

> Antes de leer: [02 · Embeddings](02-embeddings.md) (busqueda por significado) y [04](04-busqueda-lexica-bm25-fts5.md) (busqueda por palabras).

## Por que mezclar
Cada buscador falla donde el otro acierta:

| Pregunta | Palabras (FTS5) | Vector |
|---|---|---|
| "...desarrollar las **nalgas**" (sinonimo de "gluteo") | falla: la palabra no esta | acierta |
| "que ejercicio trabaja el **serrato**" (termino raro y exacto) | acierta | se despista |

El **hibrido** ejecuta los dos y **fusiona** los rankings. Problema: sus puntuaciones no se pueden sumar (BM25 da `-2.70`; el vector da distancias `0.93`; son escalas distintas).
**RRF** (*Reciprocal Rank Fusion*) lo evita: **ignora la puntuacion y usa solo la posicion**.

## RRF: la formula
Cada lista da a cada resultado `1 / (rrf + posicion)`, con `rrf = 60` por defecto y posicion = 1, 2, 3... Se suman los puntos de todas las listas. Lo que sale en las dos sube.
Son 4 lineas de codigo (`fusionar_rrf` en `fase2/buscar_hibrido.py`). Ahi `rowid` es el id numerico de un fragmento en el indice ([06](06-el-sqlite-por-dentro.md)); para leer esta guia basta pensar "id":

```python
puntos = {}
for lista in [lista_a, lista_b]:
    for posicion, rowid in enumerate(lista):                       # enumerate = arr.forEach((x, i) => ...)
        puntos[rowid] = puntos.get(rowid, 0) + 1 / (aj["rrf"] + posicion + 1)   # +1: enumerate empieza en 0
return sorted(puntos, key=puntos.get, reverse=True)[:aj["top_k"]]   # ordena por puntos y corta a top_k
```

### La cuenta a mano (de `scripts/smoke.py`)
Listas de ejemplo: `a = [10, 20, 30]` y `b = [30, 10, 40]`, rrf = 60:

| id | en a | en b | puntos |
|---|---|---|---|
| 10 | posicion 1 | posicion 2 | 1/61 + 1/62 = **0.03252** |
| 30 | posicion 3 | posicion 1 | 1/63 + 1/61 = **0.03175** |
| 20 | posicion 2 | - | 1/62 = 0.01613 |
| 40 | - | posicion 3 | 1/63 = 0.01587 |

Orden final: `[10, 30, 20, 40]`. Fijate: el 10 gana aunque no sea primero en ninguna lista; es **bueno en las dos**. Puedes comprobarlo con `.venv/bin/python scripts/smoke.py`.

El 60 no es sagrado: con `rrf` alto (p. ej. 1000) todas las posiciones valen casi igual y gana quien aparece en mas listas; con `rrf` bajo (p. ej. 1) pesa mucho ser el primero.

## Candidatos vs top_k (un fallo real que se arreglo)
Hay DOS numeros distintos, y confundirlos rompe el hibrido:

- **`top_k`** (4): cuantos fragmentos recibe el **modelo** al final.
- **`candidatos`** (20): cuantos resultados pide **cada buscador** antes de mezclar.

Antes, cada buscador devolvia solo `top_k` = 4 y el RRF recortaba otra vez a 4: **no tenia de donde elegir**.

### El caso del pecho (N=24, pregunta "que ejercicio es mejor para pecho")
El documento correcto es `e03` (Press de banca plano, "...hasta rozar el pecho... Trabaja pectoral mayor").

**Antes (cada buscador devolvia 4):**
- Vector: `e09, r01, e08, e06` (no trae `e03`)
- Palabras: `e09, r01, n01, e03` (`e03` en 4a posicion)
- Fusion: `e09, r01, e08, n01` -> **`e03` se queda fuera**, y el hibrido contesta NO ENCONTRADO (peor que las palabras solas).

Cuenta (simplificada a documentos, rrf = 60): e09 = 1/61+1/61 = 0.0328; r01 = 1/62+1/62 = 0.0323; `e08` = 1/63 (solo vector, 3a) = 0.0159; `n01` = 1/63 (solo palabras, 3a) = 0.0159 -> **empate**, y el empate lo resuelve el orden de llegada;
`e03` = 1/64 = 0.0156, un pelo por debajo: fuera del top 4.

**Despues (cada buscador devuelve 20):**
- Vector (20): `e09, r01, e08, e06, e03, r03, e11, ...` (ahora si trae `e03`, 5o)
- Palabras (14): `e09, r01, n01, e03, e02, e01, e06, ...`
- Fusion: `e09, r01, e03, e06` -> **`e03` entra**.

Cuenta: `e03` = vector pos. 5 (1/65 = 0.0154) + palabras pos. 4 (1/64 = 0.0156) = **0.0310**; `e06` = 1/64 + 1/67 = 0.0306; `e08` = 1/63 + 1/73 = 0.0296. Ahora `e03` supera a los que solo eran buenos en una lista.
(Los ids de arriba son de documentos para simplificar; en el indice real son fragmentos y un documento puede aparecer dos veces.)

### Honestidad: recuperar mejor no garantiza responder mejor
Con `e03` ya en el prompt, el modelo **siguio** contestando NO ENCONTRADO en esa corrida: la pregunta pide "el **mejor**" ejercicio y el texto de `e03` no afirma que sea el mejor, solo lo que trabaja.
La recuperacion mejoro (`e03` esta en el prompt) pero la respuesta depende tambien del modelo y de como se pregunta. Y `comparar.py` no cambio de aciertos (el caso del pecho no esta entre sus 6 preguntas).
Un buen ejercicio: reformula la pregunta ("que ejercicio trabaja el pectoral mayor?") y comprueba que ahora si responde.

## Donde verlo en la UI
Columna **Hibrido**: muestra las tres listas lado a lado (`vector (20)`, `lexico (14)`, `fusion RRF (4)`); en negrita los candidatos que llegaron a la fusion. Los ajustes `top_k`, `candidatos` y `rrf` estan en el panel ([08](08-ajustes.md)).
Siguiente: [06 · El SQLite por dentro](06-el-sqlite-por-dentro.md).
