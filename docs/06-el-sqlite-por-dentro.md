# 06 · El SQLite por dentro: tres tablas y un `rowid` que las une

> Antes de leer: [03 · Chunking](03-chunking.md). Nociones de SQL basico (`SELECT`, `INSERT`, `JOIN`) bastan.

## Un solo archivo
`index/ragpro.sqlite` **es** la base de datos entera (todos los indices dentro): sin servidor, sin instalar nada (como un JSON gigante con indices, pero consultable con SQL).
Python lo abre con `sqlite3.connect(ruta)`, que **crea el archivo si no existe** (ver `abrir_db` en `fase2/indexar.py`). Hay UN solo archivo para todos los corpus: cada indice es un juego de tablas cuyo nombre empieza por su **clave** (`comun.clave_indice(fuente, n)`):

| Clave | Corpus |
|---|---|
| `demo24`, `demo500`, `demo5000` | Demo con ese N |
| `demo2` | Demo 2 (corpus fijo, sin N) |
| `mios` | tus documentos subidos |
| `ambos24`, `ambos500`... | Demo con ese N + tus documentos (depende de N, como Demo) |

Para depurar: un solo archivo que abrir, y `SELECT * FROM indices_meta` lista que indices hay. Unica excepcion: el grafo HNSW (vectorlite) no se puede guardar en SQLite y vive en `index/hnsw/<clave>.hnsw` (ver [14](14-hnsw.md)); es derivado y se reconstruye solo.

## Las tres tablas de cada indice
`indexar.py` hace tres `CREATE` por clave. Abajo, con la clave `demo24` (N = 24: 37 fragmentos, filas, en cada una):

| Tabla | Que guarda | Para que |
|---|---|---|
| `demo24_chunks` | `id`, `doc_id`, `texto` del fragmento | El texto real que se manda al LLM |
| `demo24_vec` | el vector (1024 numeros) de cada fragmento | Busqueda por significado (extension **sqlite-vec**) |
| `demo24_fts` | el indice de palabras de cada fragmento | Busqueda por palabras (modulo **FTS5**, ya incluido en SQLite) |

Una fila real de `demo24_chunks`:
```
(1, 'e01', 'Sentadilla trasera con barra. Ejercicio base de fuerza para piernas. La barra apoya sobre los trapecios, ...')
```
Y de `demo24_vec` (una columna `embedding`): 4096 bytes = 1024 numeros de 4 bytes (`float32`, un `Float32Array` de JS). `vector_a_bytes()` convierte la lista de Python a esos bytes con `struct.pack`.

## El `rowid` es el "join"
Las tres tablas **no** se enlazan con claves foraneas: usamos el mismo numero en las tres. El fragmento 13 es la fila con `id = 13` en `chunks`, `rowid = 13` en `vec_chunks` y `rowid = 13` en `fts_chunks`:

```python
rowid = i + j + 1                                   # indexar.py: mismo id en las tres tablas
db.execute("INSERT INTO demo24_chunks VALUES (?, ?, ?)", (rowid, doc_id, texto))
db.execute("INSERT INTO demo24_vec(rowid, embedding) VALUES (?, ?)", (rowid, vector_a_bytes(...)))
db.execute("INSERT INTO demo24_fts(rowid, texto) VALUES (?, ?)", (rowid, texto))
```
Asi cada buscador devuelve solo **rowids** (`[13, 1, 5, 6]`) y `demo24_chunks` los convierte en texto:
`SELECT doc_id, texto FROM demo24_chunks WHERE id = ?`. Y el RRF fusiona esos mismos rowids ([05](05-hibrido-rrf-candidatos.md)): como el rowid es identico en todas partes, "el mismo fragmento" es "el mismo numero".
(Si reordenaras filas en una tabla y no en otras, todo se descuadraria: por eso `indexar` las borra y las reconstruye juntas.)

## Las otras tablas que ves son internas
Si abres el archivo con un visor veras mas tablas: `demo24_vec_info`, `demo24_vec_chunks`, `demo24_vec_rowids`, `demo24_vec_vector_chunks00` (las crea **sqlite-vec** para guardar los vectores por bloques) y `demo24_fts_data`, `demo24_fts_idx`, `demo24_fts_content`, `demo24_fts_docsize`, `demo24_fts_config` (las crea **FTS5**: el indice invertido, los tamanos de documento para BM25...). Tambien `sqlite_sequence`.
**No las toques ni las consultes**: son detalles de implementacion de las dos tablas virtuales (`CREATE VIRTUAL TABLE`); una tabla virtual es una "tabla" cuyo contenido gestiona un modulo, no SQLite directamente.
No las escribimos nosotros: aparecen solas al crear `demo24_vec` y `demo24_fts` (y se borran con ellas al reindexar).

## Consultas para curiosear
Con `.venv/bin/python` (la extension hay que cargarla; por eso se usa `abrir_db`, no `sqlite3` a pelo):

```python
from fase2.indexar import abrir_db
db = abrir_db()   # index/ragpro.sqlite
print(db.execute("SELECT clave, fragmentos, fecha FROM indices_meta").fetchall())   # que indices hay
print(db.execute("SELECT doc_id, count(*) FROM demo24_chunks GROUP BY doc_id").fetchall())   # fragmentos por documento
print(db.execute("SELECT rowid, bm25(demo24_fts) FROM demo24_fts WHERE demo24_fts MATCH '\"serrato\"'").fetchall())
```
El comando `sqlite3` de la terminal (si lo tienes) tambien abre el archivo y lee `demo24_chunks` y `demo24_fts`, pero no `demo24_vec`: necesita la extension (ver Troubleshooting del [README](../README.md)).

## Estado del indice: `indices_meta`
Dentro de la misma base, la tabla `indices_meta` guarda una "ficha" por indice (clave, tamano de fragmento, solape, modelo, huella de los documentos, cuanto tardo, y con que version del indice se construyo su `.hnsw`). Sirve para avisar de "indice desactualizado" cuando cambias ajustes o documentos. La ficha y las tablas del indice se escriben en la misma transaccion, asi que no se pueden desincronizar (antes eso era `index/estado.json`).
Siguiente: [07 · Medir y evaluar](07-medir-y-evaluar.md).
