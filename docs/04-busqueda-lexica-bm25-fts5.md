# 04 · Busqueda lexica: indice invertido a mano (fase 1B) y FTS5 (fase 2)

> Antes de leer: [01](01-que-es-rag.md). Termino: **lexico** = "de palabras" (busca las palabras literales, no el significado).

## La idea: el indice invertido
Un **indice invertido** es lo mismo que el indice alfabetico de un libro: en vez de "documento -> palabras", guardas **"palabra -> documentos que la contienen"**.
Buscar una palabra es entonces una consulta a un dict, no recorrer todos los textos. En JS seria un `Map<string, string[]>`.

## Version a mano: `fase1/b_indice_local.py`
`construir_indice(corpus)` hace esto (el dict real es del tipo `{ "serrato": ["e08"], "barra": ["e01", "e02", ...] }`):

```python
indice = {}                                   # = const indice = {}
for doc in corpus:
    for palabra in set(palabras(doc["titulo"] + " " + doc["texto"])):   # set() = new Set(...)
        indice.setdefault(palabra, []).append(doc["id"])                # indice[palabra] ??= []; .push(id)
```

`palabras(texto)` **normaliza** (el "tokenizador": la parte que trocea el texto en palabras limpias): minusculas, sin tildes ("Gluteo", "glúteo," y "gluteo" cuentan igual) y descarta las de menos de 4 letras ("de", "el", "con" aparecen en todos los textos y no discriminan).
Esa normalizacion tambien se aplica a la pregunta: si no, "Serrato?" no encontraria "serrato".

`buscar(indice, pregunta)` puntua: cada palabra de la pregunta suma `1 / (en cuantos docs aparece)` a cada documento que la contiene.
Una palabra rara ("serrato", solo en `e08`) vale 1.0; una comun ("barra", en muchos) vale poco. Es una version casera de la idea **TF-IDF** (las palabras raras importan mas).

Con la pregunta *"que ejercicio trabaja el serrato?"* -> `["e08", ...]` a la primera. Con *"que levantamiento con barra sirve para desarrollar las nalgas?"* el indice **no tiene** la palabra "nalgas"
(`indice.get("nalgas")` es `None`): solo puede puntuar "barra", "levantamiento"... y devuelve `e02, e01, e08, e09` (e09, el correcto, queda ultimo). Ese es el limite del enfoque lexico: **no entiende sinonimos**.

## Version de verdad: FTS5 en SQLite (`fase2/buscar_lexico.py`)
**FTS5** (*Full-Text Search 5*) es un modulo de SQLite que construye ese indice invertido por ti, con un tokenizador mejor y un ranking mejor. Se crea asi (en `indexar.py`; el nombre lleva el prefijo de la clave del indice, aqui `demo24`):

```sql
CREATE VIRTUAL TABLE demo24_fts USING fts5(texto, tokenize='unicode61 remove_diacritics 2')
```
`remove_diacritics 2` = ignora tildes (como nuestro `palabras()`). Y se consulta con SQL:

```sql
SELECT rowid FROM demo24_fts WHERE demo24_fts MATCH '"serrato"' ORDER BY bm25(demo24_fts) LIMIT 4
```

En `buscar_lexico.buscar` la pregunta se convierte a `"palabra1" OR "palabra2" OR ...` (palabras de 4+ letras, entre comillas para evitar errores de sintaxis de FTS5).

### BM25: el ranking
**BM25** es la formula estandar de puntuacion textual: sube la puntuacion si la palabra aparece **mas veces** en el fragmento (con rendimientos decrecientes), si es **rara** en el corpus (como nuestro 1/n) y si el fragmento es **corto** (una mencion pesa mas en un texto corto).
SQLite devuelve `bm25()` como numero **negativo**: cuanto mas negativo, mejor (por eso el `ORDER BY bm25(...)` ascendente pone el mejor primero). Real, para `"serrato"`: fragmento 12 (`e08`) -> `-2.70`.

Un matiz que se ve en los datos: *"nalgas"* solo -> **0 resultados** (igual que el indice a mano). *"barra" OR "nalgas"* -> encuentra fragmentos por "barra", pero ninguno es de glúteo por mérito del significado.

## Mano vs FTS5
| | 1B a mano | FTS5 |
|---|---|---|
| Vive en | memoria (un dict, se pierde al parar) | disco (el .sqlite) |
| Se construye | cada vez que arranca / al reindexar | una vez, en `indexar.py` |
| Unidad | documento entero | fragmento |
| Ranking | suma de 1/n (casero) | BM25 |
| Sinonimos | no | no |

FTS5 **no es mas inteligente** en significado; es mas robusto (tokenizador, ranking, persistencia). Lo que lo complementa es el vector: [05 · Hibrido](05-hibrido-rrf-candidatos.md).
