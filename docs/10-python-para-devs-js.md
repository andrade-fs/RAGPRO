# 10 · Python para devs de JS: solo lo que aparece en este repo

> No es un curso de Python. Es una tabla de traduccion de lo que **de verdad** vas a leer en el codigo. Si algo no esta aqui, el repo no lo usa.

## Datos
| JS | Python (en el repo) | Donde |
|---|---|---|
| `{ id: "e01", titulo: "..." }` (objeto) | `{"id": "e01", "titulo": "..."}` (**dict**; las claves van entre comillas) | `data/actividades.json` cargado con `json.load` |
| `obj.titulo` | `doc["titulo"]` (los dict no tienen `.propiedad`) | todo el repo |
| `obj.x ?? 0` | `puntos.get(id, 0)` (valor por defecto si no existe la clave) | `buscar_hibrido.py` |
| `obj[k] ??= []; obj[k].push(v)` | `indice.setdefault(k, []).append(v)` | `b_indice_local.py` |
| `[1, 2, 3]` (array) | `[1, 2, 3]` (**list**) | todo |
| `arr.push(x)` | `lista.append(x)` | todo |
| `new Set(arr)` | `set(lista)` | `b_indice_local.py` |
| `arr.slice(0, 4)` / `arr.slice(4)` | `lista[:4]` / `lista[4:]` (slicing) | `ranking[:aj["top_k"]]` |
| `arr.at(-1)` | `lista[-1]` (indice negativo = desde el final) | `trocear()` |
| `[a, b] = [1, 2]` (destructuring) | `a, b = 1, 2`; `for rowid, distancia in filas:` | `buscar_vector.py` |
| `null` / `undefined` | `None` | `limite=None`, `avisar=None` |
| `true` / `false` | `True` / `False` | `no_cabe: True` |

## Control de flujo
| JS | Python | Nota |
|---|---|---|
| `for (const x of arr) { ... }` | `for x in lista:` | **sin llaves: la indentacion (4 espacios) es la sintaxis** |
| `for (let i = 0; i < n; i += 32)` | `for i in range(0, n, 32):` | `range(inicio, fin, paso)`; `fin` no incluido |
| `arr.forEach((x, i) => ...)` | `for i, x in enumerate(lista):` | `buscar_hibrido.py` |
| `if (a) {} else if (b) {} else {}` | `if a: ... elif b: ... else: ...` | dos puntos, sin parentesis |
| `a && b`, `a \|\| b`, `!a` | `a and b`, `a or b`, `not a` | |
| `cond ? x : y` | `x if cond else y` | `ficha = ... if existe else ...` |
| `a === b` | `a == b` | no convierte tipos como el `==` de JS: `"1" == 1` es `False` |
| `try { } catch (e) { } finally { }` | `try: ... except Exception as error: ... finally: ...` | `servidor.py`, `smoke.py` |
| `throw new Error("x")` | `raise ValueError("x")` | `servidor.py` |

## Funciones
| JS | Python |
|---|---|
| `function f(a, b = 5) { return a + b }` | `def f(a, b=5): return a + b` |
| `(x) => x * 2` | `lambda x: x * 2` (solo en `servidor.py`, el callback de progreso) |
| `f(...args)` (spread) | `f(*args)`: `struct.pack("%df" % n, *vector)` en `indexar.py` |
| callback `onProgress(done, total)` | se pasa una funcion como argumento: `indexar(ruta, corpus, aj, avisar)` |
| objeto `options` con defaults | `aj=comun.AJUSTES`: el parametro por defecto es el dict de ajustes |
| `sorted = arr.sort((a, b) => b - a)` | `sorted(puntos, key=puntos.get, reverse=True)`: ordena las **claves** del dict segun su valor |

**Cuidado:** en Python el parametro por defecto se evalua UNA vez al definir la funcion. Aqui es seguro porque nunca se modifica `aj` (solo se lee).

## Strings
| JS | Python | Donde |
|---|---|---|
| `` `Hola ${x}` `` | `"Hola %s" % x`, `"%d fragmentos" % n`, `"%.5f" % coste` (el repo **no usa f-strings**) | `print` en todos los scripts |
| `s.split(". ")` / `arr.join(", ")` | `s.split(". ")` / `", ".join(lista)` (**el join es del separador**, no de la lista) | `trocear()` |
| `s.trim()` / `s.toLowerCase()` | `s.strip()` / `s.lower()` | |
| `s.includes("x")` / `"x" in s` | `"x" in s` (tambien vale para listas y dicts) | |

## Modulos y ejecucion
| JS | Python | Donde |
|---|---|---|
| `import fs from "fs"` | `import os` | cabecera de cada archivo |
| `import { a, b } from "./x.js"` | `from fase2.indexar import abrir_db, trocear` | `servidor.py` |
| `export function f()` | cualquier `def` de nivel superior ya es importable | `comun.py` |
| `if (require.main === module)` | `if __name__ == "__main__":` | scripts de `fase1/` y `fase2/`: el bloque solo corre si ejecutas el archivo, no si lo importas |
| `node archivo.js` | `python archivo.py` (o `python -m fase2.indexar` para modulos dentro de un paquete) | ver abajo |
| `process.argv[2]` | `sys.argv[1]` | `sys.argv[0]` es el script; los argumentos empiezan en 1 |
| `process.env.X` | `os.environ.get("X", "valor_por_defecto")` | `comun.py` |
| `npm install` / `package.json` / `node_modules` | `pip install -r requirements.txt` / `requirements.txt` / `.venv/` | ver README |
| `fetch(url, {method, body})` | `urllib.request.urlopen(urllib.request.Request(url, data, headers))` | `comun.py` (libreria estandar: sin `requests`) |
| `JSON.parse` / `JSON.stringify` | `json.loads` / `json.dumps` (`json.load`/`json.dump` para archivos) | |
| `fs.readFileSync(ruta, "utf8")` | `open(ruta, encoding="utf-8").read()` | |

### Por que `python -m fase1.b_indice_local` y no `python fase1/b_indice_local.py`
Con `-m` Python resuelve el nombre como modulo desde la carpeta actual (la raiz del repo): asi `import comun` funciona sin trucos. Es como lanzar un script con las rutas de import ya apuntando a la raiz. `scripts/smoke.py` hace el truco a mano (`sys.path.insert`) porque vive en otra carpeta.

### Entorno virtual (`.venv`)
Como `node_modules` pero para Python: una carpeta con **tu** copia de las librerias y de `python`, aislada del sistema. `.venv/bin/python` ya sabe donde estan. Alternativa: "activarlo" con `source .venv/bin/activate` (el prompt muestra `(.venv)`); entonces `python` y `pip` apuntan a el. Si no lo activas, usa siempre `.venv/bin/python` y `.venv/bin/pip`.

## Fase 3 (RLM): lo poco nuevo que aparece en `fase3/rlm.py`
| JS | Python | Donde |
|---|---|---|
| `child_process.spawn("node", ["-e", codigo], { env: {} })` | `subprocess.Popen([sys.executable, "-I", "-c", CODIGO], env={}, stdin=PIPE, stdout=PIPE)` | `iniciar_hijo`: el hijo es OTRO proceso con entorno vacio |
| `child.stdin.write(JSON.stringify(m) + "\n")` | `proceso.stdin.write(json.dumps(m) + "\n")` | el padre y el hijo se hablan con una linea JSON por mensaje |
| `new Worker(...)` + `postMessage` | `threading.Thread(target=f, daemon=True).start()` + `queue.Queue` (`cola.put` / `cola.get(timeout=...)`) | un hilo lee las lineas del hijo; `get(timeout)` es como `Promise.race` con un `setTimeout` |
| closure (funcion dentro de funcion que recuerda variables) | igual: `def llamar(...)` dentro de `responder` usa `totales` de fuera | `responder`: asi cuentan tokens sin variables globales |
| `eval(codigo)` | `exec(compile(codigo, "<repl>", "exec"), espacio)`: ejecuta en un diccionario de variables (`espacio`) | **solo dentro del hijo**, y con `__builtins__` recortado |
| `(m) => ...` como mock en un test | pasar la funcion como argumento: `responder(..., llm=comun.chatear_con_llm)` y en `smoke.py` un `llm_falso` | asi se prueba el bucle sin red |
| `ast` | `ast.parse` + `ast.walk(arbol)` recorre el arbol sintactico: se usa para rechazar `import` y nombres con `__` antes de ejecutar | el hijo |

## Clases (una sola)
`class Manejador(BaseHTTPRequestHandler)` en `servidor.py`: la libreria estandar pide una clase con metodos `do_GET` y `do_POST`, como un handler. `self` es el `this` explicito (siempre el primer parametro). El resto del repo no usa clases.

## Cosas que parecen magia
- **Indentacion**: define los bloques. Mezclar tabs y espacios rompe el programa.
- **Docstring** (`"""..."""` al inicio del archivo): comentario multilinea; Python lo guarda como documentacion del modulo. Aqui es la cabecera de cada archivo.
- **`#`**: comentario de una linea (como `//`).
- **Enteros**: `7 // 2` es division entera (3), `7 / 2` es 3.5. No hay `Number` unico, pero casi nunca importa aqui.
