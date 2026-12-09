# 01 · Que es RAG (el problema y las tres respuestas)

> Nivel: cero. Solo necesitas saber que es una API HTTP. Termino nuevo = se explica la primera vez que sale; todos estan tambien en [09-glosario.md](09-glosario.md).

## El problema
Un **LLM** (modelo de lenguaje, el "ChatGPT" que llamas por API) solo sabe lo que aprendio al entrenarse. No conoce **tus** documentos. Si le preguntas
*"que ejercicio trabaja el serrato?"* y la respuesta esta en tu archivo `data/actividades.json`, no la puede adivinar: hay que **dar el texto en el prompt**
(el mensaje que le envias). Eso es lo que hace `comun.preguntar_al_llm(pregunta, contexto)`: un `fetch` a `/chat/completions` con el contexto pegado.

**RAG** (*Retrieval-Augmented Generation*, "generacion aumentada con recuperacion") es la idea: en vez de pegar TODOS los documentos,
**recuperas** (retrieve) los pocos relevantes y se los das al modelo para que **genere** la respuesta con ellos.

El conjunto de documentos donde se busca se llama **corpus**: aqui, 24 documentos reales sobre entrenamiento (ejercicios `e..`, rutinas `r..`, nutricion `n..`) mas relleno inventado para probar con 500 o 5000.

La pregunta de todo el repo es: *como elijo esos pocos documentos?* Hay tres respuestas, de peor a mejor.

## Respuesta 1: no elijas, pega todo (fase 1A)
`fase1/a_todo_en_el_prompt.py`. Con 24 documentos son ~2.700 **tokens** (un token es un trozo de palabra; ~4 caracteres en espanol; es lo que cobra el proveedor).
Funciona y acierta... pero el prompt crece con el corpus:

| Documentos | Tokens de entrada por pregunta | Coste de 6 preguntas |
|---:|---:|---:|
| 24 | 2.693 | $0.0048 |
| 500 | 41.658 | $0.0703 |
| 5000 | ~357.873 | no cabe |

"No cabe" = supera la **ventana de contexto** (128.000 tokens por defecto en este repo): el maximo que el modelo admite de una vez, como el limite de body de Express.

## Respuesta 2: indice de palabras hecho a mano (fase 1B)
`fase1/b_indice_local.py`. Un `dict` de JS-style: `palabra -> [ids de documentos que la contienen]`. Buscas las palabras de la pregunta y mandas solo los 4 mejores documentos (**top-k**, con k = 4).
El prompt baja a ~500 tokens, **sin importar el tamano del corpus**. Problema: solo encuentra palabras **identicas**. Pregunta *"nalgas"* y el texto dice *"gluteo"*: cero resultados.
(Mas en [04](04-busqueda-lexica-bm25-fts5.md).)

## Respuesta 3: indice de verdad en SQLite (fase 2)
`fase2/`. Se trocea cada documento en **fragmentos** (*chunks*, [03](03-chunking.md)) y se guardan en UN archivo `.sqlite` (`index/ragpro.sqlite`) de dos formas:

- **Vectores** (*embeddings*, [02](02-embeddings.md)): cada fragmento se convierte en una lista de 1024 numeros que representa su **significado**. Entiende sinonimos ("nalgas" ~ "gluteo"), pero se despista con terminos raros y exactos ("serrato").
- **Palabras** (**FTS5** es el buscador de palabras que ya trae SQLite; ordena con una formula llamada **BM25**; [04](04-busqueda-lexica-bm25-fts5.md)): el indice de palabras bien hecho. Acierta con terminos exactos, no entiende sinonimos.
- **Hibrido** ([05](05-hibrido-rrf-candidatos.md)): las dos a la vez, mezcladas con **RRF** (una formula que fusiona dos rankings usando solo las posiciones). Lo que falla una lo acierta la otra.

## La tesis, en una tabla
Resultados reales de `comparar.py` (6 preguntas fijas: 3 con sinonimo, 3 con termino exacto; mas honestidad en [07](07-medir-y-evaluar.md)):

| Enfoque | Tokens por pregunta (N=500) | Acierto N=24 / 500 / 5000 |
|---|---:|:---:|
| 1A todo en el prompt | 41.658 | 6 / 6 / no cabe |
| 1B indice a mano | 479 | 6 / 4 / 4 |
| Solo vectores | 438 | 6 / 5 / 4 |
| Solo palabras (FTS5) | 418 | 6 / 4 / 4 |
| Hibrido | 426 | 6 / 6 / 6 |

Lectura: a poco corpus da igual; al crecer, pegar todo se vuelve inviable (coste x14 y luego "no cabe"), y las busquedas simples fallan justo donde la otra acierta.

## Ver la diferencia en 30 segundos
`python servidor.py` (ver [README](../README.md)), pulsa los tres ejemplos y mira quien acierta en cada columna.
Para el siguiente paso: [02 · Embeddings](02-embeddings.md).
