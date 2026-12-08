# 11 · La vista de flujo: ver por dentro lo que hace cada fase

> Antes de leer: [01](01-que-es-rag.md) y [05](05-hibrido-rrf-candidatos.md). Es una guia corta: que es la vista, como leerla y como anadir un nodo.

## Que es
Cuando una columna ya tiene respuesta, su boton **Ver flujo de esta fase** abre una pantalla completa con el **grafo de esa fase**:
cada caja es un paso (pregunta -> ramas -> candidatos -> fusion -> top-k -> contexto -> modelo -> respuesta en el hibrido; equivalentes en 1A, 1B, vector y palabras)
y cada flecha lleva una etiqueta con **en que se transforma el dato** (`texto -> numeros`, `distancias -> ranking de N`, `puntos -> ids (corte en k)`, `ids -> texto [id]`...).
Los pasos se encienden en orden (boton **Reproducir** para repetirlo). Con `prefers-reduced-motion` se encienden de golpe.

Pulsa (o Tab + Enter) una caja y el panel de la derecha muestra el **dato real de TU pregunta** en ese paso: lo que entra, lo que sale y el detalle. Flechas del teclado recorren los pasos en orden; `Esc` o **Volver** cierran; las pestanas de arriba cambian de fase.

## Que ensena cada nodo (con el caso del pecho)
- **Fusion RRF** (hibrido): una tabla con cada fragmento, su puesto en vector, su puesto en palabras, la **cuenta** `1/(60+p1) + 1/(60+p2) = total` y si entra o no. Dice "la cuenta coincide con la fusion del servidor" si el recalculo del navegador da el mismo top-k.
- **Candidatos vector / palabras**: cuantos candidatos pidio (20) y cuantos devolvio (p. ej. 14 en palabras: solo esos fragmentos contienen alguna palabra de la pregunta). Los que no llegaron a la fusion salen **tachados y atenuados** con la razon: `puesto 21 en la fusion, corte en 4 (0.0133 < 0.0306)`.
- **Top-k**: los elegidos, los que se quedaron fuera y por que, y una **barra de aporte** de cada rama (en ambas / solo vector / solo palabras). Es la manera de ver *por que se pierde algo*.
- **Contexto**: los fragmentos que entran al prompt con sus tokens aproximados (1 token ≈ 4 caracteres) y de que buscador vino cada uno.
- **Llamada al modelo**: tokens de entrada/salida, ms del modelo frente al total (la diferencia es la busqueda + red), coste y el prompt completo reconstruido.
- **Respuesta**: el texto con las citas `[id]` convertidas en botones; pulsarlas salta al nodo Contexto y resalta el fragmento citado.
- **1A**: si el corpus no cabe, el nodo "Armar el prompt" se pone en rojo y modelo/respuesta quedan apagados (no se llamo).

## De donde salen los datos (y lo que no hay)
**Solo del frontend**: la vista usa lo que la API ya devuelve (`r.listas`, `r.fragmentos`, tokens, ms, coste) mas una "foto" de la pregunta (ajustes, corpus e indice en el momento de preguntar), asi que explica *esa* respuesta aunque cambies ajustes despues. No se anadio nada al backend.

Lo que el servidor **no manda** se marca *"No disponible en la API"* en el panel. Hoy falta:

| Dato | Que aportaria |
|---|---|
| Similitud (o distancia) de cada resultado del vector | Ver cuanto se parece de verdad y elegir un umbral con datos |
| Puntuacion BM25 de cada fragmento | Entender por que una palabra rara pesa mas |
| Candidatos mas alla del top-k en vector / palabras / 1B solos | Ver lo que quedo por debajo del corte tambien en las fases sin hibrido (hoy solo el hibrido muestra 20) |
| Palabras y consulta que uso realmente cada busqueda | Hoy se recalculan en el navegador con la misma regla (puede desviarse si cambia el backend) |
| En 1B: cuantos documentos tiene cada palabra y la puntuacion de cada documento | Mostrar la cuenta `1/num_docs` real |
| El vector de la pregunta (o solo su dimension) | Ensenar el embedding real |
| Tiempo de cada paso (embedding, busqueda, fusion) | Hoy solo se conoce el del modelo y el total |
| Prompt y contexto reales enviados (y en 1A, los ids leidos) | Hoy se **reconstruyen** con los fragmentos devueltos |
| Total de fragmentos del indice para los indices hechos por `comparar.py` (no tienen "ficha") | Poner "vs 37 vectores" en vez de "vs todos" |

## Como anadir un nodo
Todo esta en el segundo `<script>` de `web/index.html` (sin librerias). La vista no necesita un archivo aparte porque `servidor.py` solo sirve `index.html`.

1. **Una funcion que devuelve el HTML del panel** a partir del contexto `c` (`c.r` = respuesta de la API, `c.aj` = ajustes, `c.pregunta`, `c.corpus`, `c.indice`, `c.ms`):
   ```js
   function datoMiPaso(c) {
     return "<p>El modelo recibio <b>" + fmt(c.r.tokens_entrada) + "</b> tokens.</p>" + noDisponible("el tiempo de este paso.");
   }
   ```
2. **Un objeto en `FLUJOS[fase].nodos`**:
   ```js
   { id: "mi_paso", col: 1, fila: 3, paso: 3, tipo: "fus", titulo: "Mi paso", desc: "Que hace, en una frase.",
     resumen: function (c) { return "texto corto dentro de la caja"; },
     entra: function (c) { return "lo que entra"; }, sale: function (c) { return "lo que sale"; },
     estado: function (c) { return "ok"; },     // opcional: "ok", "error" (rojo) o "apagado" (no se ejecuto)
     dato: datoMiPaso }
   ```
   `col` es 0 (izquierda), 1 (centro) o 2 (derecha); `fila` baja por el grafo; `paso` es el **orden de encendido** (dos nodos con el mismo `paso` se encienden a la vez: ramas en paralelo); `tipo` da el color (`vec`, `lex`, `idx`, `fus`, `llm`, `neutro`).
3. **Una flecha** en `FLUJOS[fase].flechas`: `["desde_id", "hasta_id", "tipo de dato que viaja"]`.

Los pasos que se repiten (pregunta, contexto, modelo, respuesta) son funciones `nodoPregunta(fila, paso)`, `nodoContexto(...)`... que devuelven el objeto; si lo tuyo es comun a varias fases, haz lo mismo.

## Verlo funcionando
Con el servidor en marcha: pregunta *"que ejercicio es mejor para pecho"* (corpus Demo, N = 24), pulsa **Ver flujo de esta fase** en el **Hibrido**, abre **Fusion RRF** y busca `e03`: lo veras en el puesto 3 con `1/(60+5) + 1/(60+4) = 0.0310`. Ahora baja **candidatos** a 4 en Ajustes, repite, y mira como `e03` desaparece de la tabla: es el fallo de [05](05-hibrido-rrf-candidatos.md), visible.
