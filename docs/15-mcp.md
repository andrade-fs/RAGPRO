# 15 · Fase 4: el RAG como herramienta de un agente (servidor MCP)

> Antes de leer: [01](01-que-es-rag.md), [05](05-hibrido-rrf-candidatos.md) y [06](06-el-sqlite-por-dentro.md). Esta guia explica `fase4/servidor_mcp.py`: el mismo buscador hibrido, pero ofrecido como **tools** que un agente decide cuando usar. Funciona **sin LLM propio** (el cliente MCP trae el suyo): solo necesita Ollama para vectorizar la pregunta.

## Que es un servidor MCP
**MCP** (Model Context Protocol) es un protocolo para que una aplicacion con un modelo (Claude Desktop, Claude Code, un IDE, tu propio agente) descubra y llame **herramientas** de otro programa. Es como una API REST con tres diferencias: las herramientas se **describen solas** (nombre, para que sirven, parametros con tipos), el modelo las ve y **decide** si llamarlas, y el transporte mas simple es **stdio**: el cliente lanza tu script como proceso hijo y se hablan por stdin/stdout con JSON-RPC (una peticion JSON por linea). Sin puertos, sin red, sin autenticacion: por eso aqui es 100% local.

En JS seria: un `server.tool("buscar_documentos", schema, handler)` del SDK de Node. En Python, `@mcp.tool()` sobre una funcion normal: el SDK lee los **type hints y el docstring** y construye la descripcion y el esquema de parametros que ve el modelo (por eso los docstrings de los tools estan escritos para el modelo, no para ti).

## Por que demuestra "RAG como herramienta" y no "todo en el prompt"
| | Fases 1-3 | Fase 4 (MCP) |
|---|---|---|
| Quien decide que buscar | El programa (`servidor.py`, `comparar.py`): siempre busca una vez con la pregunta tal cual | El **modelo**: reformula, busca varias veces o no busca |
| Como llega el texto al modelo | El programa lo pega en el prompt antes de preguntar | El modelo lo **pide** y recibe el resultado como respuesta de una tool |
| Si el contexto no basta | Responde NO ENCONTRADO | Llama a `ampliar_contexto` y vuelve a intentarlo |
| Que hay en el prompt al empezar | Pregunta + fragmentos | Pregunta + la descripcion de 3 tools (unos cientos de tokens) |

Es el mismo `fase2/buscar_hibrido.py` por debajo: la fase 4 no anade logica de busqueda, solo la **expone**. Lo que cambia es quien lleva el volante. (Es la idea que RLM de la [fase 3](12-rlm.md) lleva al extremo: el modelo explora; aqui explora con buscadores en vez de con codigo.)

## Las tres tools
| Tool | Parametros | Devuelve |
|---|---|---|
| `listar_fuentes()` | - | Los indices que hay ahora mismo en `index/ragpro.sqlite` (tabla `indices_meta`): `fuente`, `n`, fragmentos, modelo, fecha |
| `buscar_documentos(pregunta, fuente, n, top_k)` | `fuente`: `demo`, `demo2`, `mios`, `ambos`; `n` solo cuenta en `demo` y `ambos`; `top_k` por defecto 4 | Los mejores fragmentos (vector + FTS5 + RRF): `chunk_id`, `doc_id`, `texto`, `puntuacion` RRF y la posicion que tuvo en cada buscador |
| `ampliar_contexto(chunk_id, modo, vecinos)` | `modo`: `"vecinos"` (por defecto, `vecinos` = 2 antes y despues) o `"documento"` (entero) | Los fragmentos de ese documento alrededor del que se pidio |

Decisiones de diseno (para que no sorprendan al leer el codigo):
- **`chunk_id` = `"demo24:17"`**: la clave del indice + el id del fragmento. Asi `ampliar_contexto` solo necesita ese texto; si fuera el numero a secas, el modelo tendria que acordarse de la fuente y del `n`.
- **`puntuacion`**: `fusionar_rrf` solo devuelve ids ordenados, sin puntos. El tool recalcula la suma `1/(rrf+posicion)` solo para mostrarla (una linea). No es un coseno: sirve para comparar los resultados **de una misma llamada**, no entre llamadas. Con `posicion_en_vector` y `posicion_en_palabras` se ve que buscador acerto: `null` = ese buscador no lo trajo.
- **Los ajustes** son los de `comun.AJUSTES` (candidatos 20, rrf 60...) y no los de `ajustes.json` del panel: el servidor MCP no depende de la pantalla. Solo `top_k` se puede pasar por llamada.
- **Los errores esperados** (fuente que no existe, Ollama apagado, `chunk_id` mal formado) se lanzan como `ToolError`: su mensaje **le llega al modelo** ("no hay indice demo77; disponibles: ..."), que asi puede corregirse. Cualquier otra excepcion se oculta (el SDK solo dice "Error executing tool").
- **Nunca `print()`**: stdout es el canal del protocolo; un `print` lo corrompe. Los logs del SDK van a stderr.
- **Sin escritura**: ningun tool indexa ni borra. Es solo lectura sobre lo que ya hay indexado.

## Como probarlo
Requisitos: haber seguido el README (`.venv`, Ollama con `bge-m3` arrancado y al menos un indice, por ejemplo `.venv/bin/python -m fase2.indexar 24`). Instala la dependencia nueva: `.venv/bin/pip install -r requirements.txt` (anade `mcp`, el SDK oficial).

**1. Levantarlo a mano** (solo para ver que arranca; se queda esperando JSON por stdin, sale con Ctrl+C):
```sh
.venv/bin/python fase4/servidor_mcp.py
```
**2. Con el MCP Inspector** (una pantalla web para llamar a los tools a mano; necesita Node):
```sh
npx @modelcontextprotocol/inspector .venv/bin/python fase4/servidor_mcp.py
```
Abre la URL que imprime, pulsa **Connect**, pestana **Tools** -> **List Tools** -> elige `buscar_documentos` y rellena `pregunta`. Tambien hay modo terminal, sin navegador (asi se probo; usa rutas absolutas):
```sh
npx @modelcontextprotocol/inspector --cli $PWD/.venv/bin/python $PWD/fase4/servidor_mcp.py --method tools/list
npx @modelcontextprotocol/inspector --cli $PWD/.venv/bin/python $PWD/fase4/servidor_mcp.py --method tools/call \
  --tool-name buscar_documentos --tool-arg pregunta="que levantamiento con barra sirve para desarrollar las nalgas?" --tool-arg fuente=demo --tool-arg n=24
```
**3. Con un cliente MCP real** (Claude Desktop, Claude Code, Cursor...). Se registra el comando que lanza el servidor, con rutas absolutas. En Claude Code:
```sh
claude mcp add ragpro -- $PWD/.venv/bin/python $PWD/fase4/servidor_mcp.py
```
En Claude Desktop, el mismo comando en `claude_desktop_config.json`:
```json
{ "mcpServers": { "ragpro": { "command": "/ruta/a/RAGPRO-v2/.venv/bin/python", "args": ["/ruta/a/RAGPRO-v2/fase4/servidor_mcp.py"] } } }
```
No hace falta estar en la raiz del repo: el script se coloca solo (`os.chdir`) porque `comun.py` lee `.env`, `data/` e `index/` con rutas relativas. Pregunta, por ejemplo, *"usa ragpro: cuantos dias de vacaciones tengo?"* (con el indice `mios` hecho).
**4. Sin cliente, desde Python** (un cliente minimo con el mismo SDK):
```python
import asyncio
from mcp import Client
from mcp.client.stdio import StdioServerParameters

async def main():
    params = StdioServerParameters(command="/ruta/.venv/bin/python", args=["/ruta/fase4/servidor_mcp.py"])
    async with Client(params) as c:
        r = await c.call_tool("buscar_documentos", {"pregunta": "que ejercicio trabaja el serrato?", "fuente": "demo", "n": 24})
        print(r.structured_content)
asyncio.run(main())
```
Sin red ni Ollama, `.venv/bin/python scripts/smoke.py` comprueba que el modulo importa y que los 3 tools estan registrados.

## Ejemplo: pregunta -> tool calls -> resultado
Pregunta del usuario al agente: *"que levantamiento con barra sirve para desarrollar las nalgas?"* (lo siguiente es salida real del servidor con el indice `demo24`; el agente decide cada paso).

1. El agente no sabe que hay indexado: `listar_fuentes()` -> `[{"fuente": "demo", "n": 24, "fragmentos": 37, ...}, {"fuente": "demo", "n": 500, ...}, {"fuente": "demo2", "n": null, ...}, {"fuente": "mios", "n": null, "fragmentos": 6, ...}, ...]`
2. Busca: `buscar_documentos(pregunta="levantamiento con barra para desarrollar las nalgas", fuente="demo", n=24, top_k=2)` ->
```json
[{"puesto": 1, "chunk_id": "demo24:13", "doc_id": "e09", "puntuacion": 0.03252, "posicion_en_vector": 1, "posicion_en_palabras": 2,
  "texto": "Hip thrust con barra. Espalda alta apoyada en un banco y barra sobre la cadera... Es el mejor ejercicio aislado para gluteo mayor..."},
 {"puesto": 2, "chunk_id": "demo24:1", "doc_id": "e01", "puntuacion": 0.032, "posicion_en_vector": 2, "posicion_en_palabras": 3,
  "texto": "Sentadilla trasera con barra. Ejercicio base de fuerza para piernas... Tres a cinco series de cinco a ocho repeticiones."}]
```
   (Nota: "nalgas" no aparece en ningun documento; el vector lo une con "gluteo" y el FTS5 acierta por "barra". Es la complementariedad de [05](05-hibrido-rrf-candidatos.md).)
3. El agente responde "el hip thrust con barra [e09]". Pero si el usuario sigue con *"y la sentadilla, tiene alguna precaucion?"*, el fragmento `demo24:1` parece cortado: `ampliar_contexto(chunk_id="demo24:1", modo="vecinos", vecinos=1)` ->
```json
{"doc_id": "e01", "modo": "vecinos", "fragmentos_del_documento": 2, "fragmentos": [
  {"chunk_id": "demo24:1", "texto": "Sentadilla trasera con barra. Ejercicio base de fuerza... "},
  {"chunk_id": "demo24:2", "texto": "Sentadilla trasera con barra. Si aparece dolor lumbar, revisar la posicion de la cadera antes de sumar peso.."}]}
```
   La precaucion estaba en el **fragmento siguiente**, que el top-k no habia traido. En las fases 1-3 esa respuesta seria NO ENCONTRADO; aqui el agente "va a por mas".

## Limites honestos
- **El modelo puede no usar los tools** (o usarlos mal): depende de la descripcion que ve y de lo capaz que sea. Si no busca, no hay RAG. Por eso los docstrings importan.
- **Cada tool call es una vuelta mas de conversacion** (latencia y tokens). Con 24 documentos, pegar todo ([fase 1](01-que-es-rag.md)) sigue siendo mas simple; la ventaja aparece cuando el corpus no cabe o es privado/cambiante.
- **Los fragmentos repiten el titulo** (lo hace `trocear()`, [03](03-chunking.md)), y `ampliar_contexto` los devuelve tal cual, sin limpiarlos ni quitar el solape.
- **"Vecino" = mismo documento y id consecutivo**: los fragmentos de un documento se guardan seguidos al indexar, no hay una columna "posicion". Si un dia el indexado cambia eso, hay que cambiar el tool.
- **Es una demo local**: sin autenticacion ni limite de uso, solo lectura. No lo expongas a una red.
