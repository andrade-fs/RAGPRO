# 06 · El SQLite por dentro: tres tablas y un `rowid` que las une

> Antes de leer: [03 · Chunking](03-chunking.md). Nociones de SQL basico (`SELECT`, `INSERT`, `JOIN`) bastan.

## Un solo archivo
`index/ragpro_24.sqlite` (4 MB) **es** la base de datos entera: sin servidor, sin instalar nada (como un JSON gigante con indices, pero consultable con SQL).
Python lo abre con `sqlite3.connect(ruta)`, que **crea el archivo si no existe** (ver `abrir_db` en `fase2/indexar.py`). Hay un archivo por corpus: `ragpro_24.sqlite`, `ragpro_500.sqlite`, `ragpro_5000.sqlite`, `ragpro_mios.sqlite`, `ragpro_ambos.sqlite`.

## Las tres tablas que creamos nosotros
`indexar.py` hace tres `CREATE`. Con N = 24 salen 37 fragmentos (filas) en cada una:

| Tabla | Que guarda | Para que |
|---|---|---|
| `chunks` | `id`, `doc_id`, `texto` del fragmento | El texto real que se manda al LLM |
| `vec_chunks` | el vector (1024 numeros) de cada fragmento | Busqueda por significado (extension **sqlite-vec**) |
| `fts_chunks` | el indice de palabras de cada fragmento | Busqueda por palabras (modulo **FTS5**, ya incluido en SQLite) |

Una fila real de `chunks`:
```
(1, 'e01', 'Sentadilla trasera con barra. Ejercicio base de fuerza para piernas. La barra apoya sobre los trapecios, ...')
```
Y de `vec_chunks` (una columna `embedding`): 4096 bytes = 1024 numeros de 4 bytes (`float32`, un `Float32Array` de JS). `vector_a_bytes()` convierte la lista de Python a esos bytes con `struct.pack`.

## El `rowid` es el "join"
Las tres tablas **no** se enlazan con claves foraneas: usamos el mismo numero en las tres. El fragmento 13 es la fila con `id = 13` en `chunks`, `rowid = 13` en `vec_chunks` y `rowid = 13` en `fts_chunks`:

```python
rowid = i + j + 1                                   # indexar.py: mismo id en las tres tablas
db.execute("INSERT INTO chunks VALUES (?, ?, ?)", (rowid, doc_id, texto))
db.execute("INSERT INTO vec_chunks(rowid, embedding) VALUES (?, ?)", (rowid, vector_a_bytes(...)))
db.execute("INSERT INTO fts_chunks(rowid, texto) VALUES (?, ?)", (rowid, texto))
```
Asi cada buscador devuelve solo **rowids** (`[13, 1, 5, 6]`) y `chunks` los convierte en texto:
`SELECT doc_id, texto FROM chunks WHERE id = ?`. Y el RRF fusiona esos mismos rowids ([05](05-hibrido-rrf-candidatos.md)): como el rowid es identico en todas partes, "el mismo fragmento" es "el mismo numero".
(Si reordenaras filas en una tabla y no en otras, todo se descuadraria: por eso `indexar` las borra y las reconstruye juntas.)

## Las otras tablas que ves son internas
Si abres el archivo con un visor veras mas tablas: `vec_chunks_info`, `vec_chunks_chunks`, `vec_chunks_rowids`, `vec_chunks_vector_chunks00` (las crea **sqlite-vec** para guardar los vectores por bloques) y `fts_chunks_data`, `fts_chunks_idx`, `fts_chunks_content`, `fts_chunks_docsize`, `fts_chunks_config` (las crea **FTS5**: el indice invertido, los tamanos de documento para BM25...). Tambien `sqlite_sequence`.
**No las toques ni las consultes**: son detalles de implementacion de las dos tablas virtuales (`CREATE VIRTUAL TABLE`); una tabla virtual es una "tabla" cuyo contenido gestiona un modulo, no SQLite directamente.
No las escribimos nosotros: aparecen solas al crear `vec_chunks` y `fts_chunks`.

## Consultas para curiosear
Con `.venv/bin/python` (la extension hay que cargarla; por eso se usa `abrir_db`, no `sqlite3` a pelo):

```python
from fase2.indexar import abrir_db
db = abrir_db("index/ragpro_24.sqlite")
print(db.execute("SELECT doc_id, count(*) FROM chunks GROUP BY doc_id").fetchall())   # fragmentos por documento
print(db.execute("SELECT rowid, bm25(fts_chunks) FROM fts_chunks WHERE fts_chunks MATCH '\"serrato\"'").fetchall())
```
El comando `sqlite3` de la terminal (si lo tienes) tambien abre el archivo y lee `chunks` y `fts_chunks`, pero no `vec_chunks`: necesita la extension (ver Troubleshooting del [README](../README.md)).

## Estado del indice y `estado.json`
Aparte, `servidor.py` guarda en `index/estado.json` una "ficha" de cada indice (tamano de fragmento, solape, modelo, huella de los documentos, cuanto tardo). Sirve para avisar de "indice desactualizado" cuando cambias ajustes o documentos. Se puede borrar sin riesgo (los indices sobreviven).
Siguiente: [07 · Medir y evaluar](07-medir-y-evaluar.md).
