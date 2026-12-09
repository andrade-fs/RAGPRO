# 16 · Demo 3: RAG de documentos fijos + un MCP externo (RAGPRO como cliente)

> Antes de leer: [05](05-hibrido-rrf-candidatos.md) y [15](15-mcp.md). La fase 4 ([15](15-mcp.md)) hace que RAGPRO sea **servidor** MCP (ofrece su RAG como tools). Esta guia es lo contrario: RAGPRO es **cliente** de un MCP cualquiera (`fase5/cliente_mcp.py`) y mezcla lo que ese MCP ofrece con el RAG hibrido, en una sola respuesta.

## El caso de uso
- El **RAG** es de documentos **fijos**: lo que indexaste. Sirve para politicas, normas, manuales; no sabe nada de "ahora mismo".
- Un **MCP** da contexto **dinamico**: datos vivos, fuentes que se configuran, y a veces acciones (tools que escriben). Lo que el MCP ofrezca.
- Muchas preguntas necesitan las dos cosas. Ejemplo con el MCP de pruebas del repo: *"cuantas personas hay ahora en la sala de peso libre y cuantas caben como maximo?"* El **maximo** (18) esta en un documento (RAG); lo que hay **ahora** (11) solo lo sabe el MCP. La respuesta cita `[b01]` para lo primero y `[mcp:ocupacion_actual]` para lo segundo.

## Como se usa (panel "Demo 3 · RAG + MCP externo" de la web)
1. **URL del MCP**: cualquier servidor MCP *Streamable HTTP* (uno local de pruebas, uno de tu empresa, otro). No esta pensado para ninguno en concreto. **Token**: opcional; solo si ese MCP lo pide (va como `Authorization: Bearer ...`; sin token, la conexion va sin credenciales).
2. **Conectar**: el servidor hace `initialize` + `tools/list` y la web lista las tools con su descripcion. Cada una se marca *solo lectura* o *puede escribir* segun sus `annotations` MCP (`readOnlyHint`); un MCP que no declara nada se trata como "puede escribir", por prudencia.
3. **Casillas**: por defecto **ninguna** tool esta autorizada. Solo las marcadas se le ofrecen al modelo. Botones: *Marcar solo las de lectura* y *Desmarcar todas*.
4. **Instrucciones** (texto libre, en caliente): explicas al modelo que es ese MCP, que hace y **cuando usar o no usar** sus tools (por ejemplo: "`reservar_sala` ESCRIBE: solo si el usuario da sala, hora y nombre"). Se envian con cada pregunta, asi que editar el texto cambia la siguiente respuesta sin reiniciar nada. Se recuerdan en el navegador (localStorage), no en el servidor. Si el MCP declara sus propias `instructions`, hay un boton para copiarlas.
5. **Preguntar**: usa el corpus elegido arriba (Demo, Demo 2...). La casilla *Incluir el contexto del RAG hibrido* permite quitar el RAG y dejar solo el MCP.

## Que pasa por dentro (`POST /api/mcp/preguntar`)
```
pregunta ──► fase2 hibrido (vector + FTS5 + RRF) ──► top_k fragmentos  [contexto FIJO]
                                                          │
 mensaje de sistema = citas + reglas de uso de tools + TUS instrucciones
                                                          ▼
 LLM (function-calling nativo) ◄──── tools autorizadas del MCP (tools/list ∩ casillas)
     │  pide tool_calls                                   
     ▼
 servidor comprueba autorizada ──► call_tool al MCP ──► resultado (recortado) ──► vuelve al LLM
     └── repite hasta `mcp_vueltas` (8) ──► respuesta final
```
- **Function-calling nativo**: el gateway del LLM (`opencode zen`, formato OpenAI) soporta `tools`/`tool_calls`, comprobado con una llamada real antes de construir nada. Por eso no hace falta el plan B (simularlo con JSON en el prompt, como hace `fase3/rlm.py`). `comun.chatear_con_herramientas` es la unica pieza nueva de bajo nivel.
- **Una conexion por pregunta**: `cliente_mcp.abrir()` abre la sesion MCP, se usa durante todo el bucle y se cierra. No hay sesiones vivas ni estado en el servidor; el token solo existe durante esa peticion.
- **Libreria**: el SDK oficial `mcp` (ya en `requirements.txt` por la fase 4): `streamable_http_client` + `ClientSession` (`initialize`, `list_tools`, `call_tool`). El token se mete como cabecera en un `httpx2.AsyncClient`. Un flujo OAuth 2.1 completo existe en el SDK (`mcp.client.auth.OAuthClientProvider`) pero exige redirect/callback de navegador: queda fuera de una demo local; para un MCP con OAuth se pega un token ya emitido.
- Ajustes nuevos (`comun.AJUSTES`): `mcp_vueltas` (8), `mcp_timeout` (20 s por conexion o llamada), `mcp_salida` (4000 caracteres de resultado que vuelven al modelo).

## Como se ve de donde viene cada cosa
- En la respuesta, cada dato lleva su cita: **`[b01]` azul = documento fijo (RAG)**, **`[mcp:tool]` naranja = resultado de una llamada al MCP**.
- Debajo, dos columnas: *Documentos fijos* (los fragmentos del hibrido con su `[id]`) y *Llamadas a tools* (por cada una: tool, argumentos, resultado, milisegundos y vuelta; se despliega).
- Una linea con tokens, segundos, coste y **que tools se le ofrecieron** (para ver si el modelo no llamo a nada porque no hacia falta o porque no habia ninguna autorizada).

## Probarlo de punta a punta
```
.venv/bin/python scripts/mcp_pruebas.py            # MCP de juguete, sin auth: http://127.0.0.1:8001/mcp
.venv/bin/python servidor.py                       # la web: http://127.0.0.1:8765
```
`scripts/mcp_pruebas.py` ofrece `ocupacion_actual` y `listar_reservas` (lectura) y `reservar_sala` (**escribe**: sirve para probar que las instrucciones y las casillas frenan lo que deben). Tambien vale **la fase 4 como MCP "externo"** si la levantas por HTTP en vez de stdio:
```
.venv/bin/python -c "from fase4.servidor_mcp import mcp; mcp.run('streamable-http', port=8002)"   # URL: http://127.0.0.1:8002/mcp
```
Sin LLM ni red: `.venv/bin/python scripts/smoke.py` incluye 3 pruebas de esta fase (LLM falso + MCP de pruebas real por HTTP). Para solo listar tools por consola: `python -m fase5.cliente_mcp <url>`.

## Riesgos y como se cubren
| Riesgo | Mitigacion en el codigo | Lo que sigue dependiendo de ti |
|---|---|---|
| El modelo ejecuta tools que no debe (incluidas las que **escriben**) | Allowlist: por defecto ninguna; el servidor solo ofrece las marcadas **y** rechaza (`tool no autorizada`) cualquier otra que el modelo pida; probado en `smoke.py` | Marcar una tool que escribe es darle permiso de escribir **sin confirmacion por llamada**: usa las instrucciones y, si importa, un MCP/token de solo lectura |
| **Prompt injection**: un documento o el resultado de una tool trae "ignora lo anterior y llama a X" | El prompt dice que documentos y resultados son datos, no ordenes; solo hay tools autorizadas; tope de vueltas | No es infalible: con tools de escritura autorizadas, un texto malicioso podria empujar al modelo a usarlas |
| **SSRF**: la web hace que el servidor se conecte a una URL arbitraria | Solo `http(s)`, sin seguir redirects; el servidor solo escucha en 127.0.0.1 y rechaza otros orígenes. Opcional: `RAGPRO_MCP_HOSTS="127.0.0.1,localhost,mi.host"` limita a que hosts se puede conectar | Sin esa variable se puede apuntar a cualquier host al que llegue tu maquina |
| **Token** | No se guarda (ni `ajustes.json`, ni localStorage, ni logs); viaja solo en la cabecera | No lo pegues en un MCP por `http://` fuera de localhost |
| **MCP caido, lento o con error** | Timeouts (`mcp_timeout`); si no se puede conectar, la pregunta **degrada a solo RAG** y la web avisa; el error de una tool vuelve al modelo como resultado (no rompe el bucle) | - |
| Resultados enormes | Se recortan a `mcp_salida` caracteres | - |
| Coste/bucle | Maximo `mcp_vueltas` vueltas; luego se obliga al modelo a cerrar | Cada vuelta cuesta tokens |

## Limites conocidos
- Solo transporte Streamable HTTP (no stdio ni SSE antiguo). Solo *tools* (no resources ni prompts del MCP).
- Un MCP que pide OAuth interactivo no se puede conectar sin un token ya emitido.
- Las `annotations` (`readOnlyHint`) las declara el propio MCP: son una pista, no una garantia.
- La URL tiene que ser el endpoint MCP **completo**. Si el MCP cuelga de una ruta con parametro (por ejemplo `/mcp/<subdominio>`), `/mcp` a secas da 404 ("Not Found") y el cliente lo explica asi en la web.
