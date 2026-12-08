# 03 · Chunking: por que se trocea, y que hace `trocear()`

> Antes de leer: [01](01-que-es-rag.md) y [02](02-embeddings.md).

## Por que trocear
Un **chunk** (fragmento) es un trozo de documento que se indexa y se recupera como unidad. Tres razones:

1. **Precision**: un vector resume *todo* el texto que representa. Si un documento largo habla de 10 cosas, su vector es una mezcla borrosa. Trozos pequenos = vectores mas nitidos.
2. **Coste**: al LLM solo le mandas los fragmentos recuperados, no el documento entero. Menos tokens.
3. **Limite del modelo de embeddings**: tambien tiene un maximo de texto por entrada.

Pero demasiado pequeno tambien falla: un fragmento sin contexto ("Tres series de ocho repeticiones") no dice de que ejercicio habla. Por eso `trocear()` **repite el titulo** en cada fragmento.

## Que hace `trocear(doc, aj)` en `fase2/indexar.py`
Entra un documento (`{"titulo", "texto", ...}`); sale una lista de strings:

1. Parte el texto en frases (`texto.split(". ")`).
2. Va acumulando frases en `actual`. Cuando anadir la siguiente pasaria de `aj["fragmento"]` caracteres (350 por defecto), cierra el fragmento y empieza otro.
3. Devuelve cada fragmento con el titulo delante: `"Titulo. texto del fragmento"`.

Ejemplo real con el documento `e01` (Sentadilla trasera con barra, 375 caracteres de texto):

**Fragmento = 350, solape = 0** (valores por defecto) -> 2 fragmentos:
```
[326 car.] Sentadilla trasera con barra. Ejercicio base de fuerza para piernas. La barra apoya ... Tres a cinco series de cinco a ocho repeticiones.
[109 car.] Sentadilla trasera con barra. Si aparece dolor lumbar, revisar la posicion de la cadera antes de sumar peso..
```
**Fragmento = 150** -> 3 fragmentos (mas pequenos, mas precisos, menos contexto cada uno):
```
[181] Sentadilla trasera con barra. Ejercicio base de fuerza para piernas. La barra apoya sobre los trapecios, ... siguen la linea de los pies.
[174] Sentadilla trasera con barra. Se baja hasta que el femur quede paralelo al piso y se sube ... cinco a ocho repeticiones.
[109] Sentadilla trasera con barra. Si aparece dolor lumbar, ...
```
Nota: el fragmento puede superar un poco el tamano porque nunca corta una frase por la mitad (el tamano es un **maximo orientativo**, no exacto).

## El solape (overlap)
Si una idea queda justo en el borde entre dos fragmentos, se parte y ninguno la contiene entera. El **solape** repite la ultima frase del fragmento anterior al principio del siguiente
(solo si cabe en `aj["solape"]` caracteres). Con fragmento=150 y solape=80, el tercer fragmento de `e01` empieza repitiendo "Tres a cinco series de cinco a ocho repeticiones":

```
[160] Sentadilla trasera con barra. Tres a cinco series de cinco a ocho repeticiones.. Si aparece dolor lumbar, ...
```
Por defecto el solape es **0**: con documentos cortos de una sola idea no hace falta, y cada caracter repetido son vectores y tokens extra.

## Curiosidad que no es un bug (pero extrana)
Veras `..` (dos puntos) al final de muchos fragmentos: el texto original ya acaba en `.`, y `trocear` lo une con `". "` y anade otro. Es cosmetico, pero **arreglarlo cambiaria el texto
vectorizado y los resultados**, asi que se deja tal cual (y los indices ya construidos siguen siendo validos).

## Que cambia cuando tocas los ajustes
- **Fragmento / solape** cambian *que* se guarda en el indice. Por eso, al cambiarlos, la UI marca el indice como **desactualizado** y pide **Reindexar**: el `.sqlite` sigue teniendo los trozos viejos.
- Prueba real (documentos de prueba subidos a la UI): con fragmento = 350 salian 4 fragmentos; con 100 salieron 13.
- No hay un tamano universal: prueba y mide (ver [07](07-medir-y-evaluar.md) y los ejercicios en [README.md](README.md)).

Para documentos subidos (`comun.cargar_subidos`), cada linea del archivo pasa a ser una "frase" (se unen con `". "`), asi un `.txt` con saltos de linea trocea por parrafos aunque no tenga puntos.

Siguiente: [04 · Busqueda lexica](04-busqueda-lexica-bm25-fts5.md).
