# 02 · Embeddings: un vector es una direccion en un mapa de significados

> Antes de leer: [01](01-que-es-rag.md). Idea previa: una lista de numeros (`[0.1, -0.3, ...]`) es lo mismo en JS y en Python.

## Que es un embedding
Un **embedding** (o "vector") convierte un texto en una lista de numeros de longitud fija. Un modelo especial (aqui **bge-m3**, que corre en tu maquina con **Ollama**, un programa que ejecuta modelos de IA en local y los expone por HTTP)
se entreno para que **textos con significado parecido den listas parecidas**. Es como un mapa: cada texto es un punto, y los que hablan de lo mismo quedan cerca.

Dato real de este repo (`comun.vectorizar("nalgas")`):

- Devuelve **1024 numeros** (la "dimension"). Los primeros cinco: `[0.0067, 0.0262, -0.0229, 0.0161, -0.0216]`.
- Esta **normalizado**: su longitud (norma) es 1.0. Esto simplifica la matematica de abajo.

Que 1024 numeros "signifiquen" algo no es interpretable por una persona: ninguna posicion individual quiere decir "gluteo". Solo importa la **distancia entre vectores**.

## Similitud coseno: "cuanto apuntan en la misma direccion"
Para comparar dos vectores se usa la **similitud coseno**: 1 = misma direccion (mismo significado), 0 = sin relacion, valores negativos = opuestos.
Con vectores normalizados es simplemente multiplicar posicion a posicion y sumar (el *producto escalar*):

```python
sim = sum(x * y for x, y in zip(a, b))     # en JS: a.reduce((s, x, i) => s + x * b[i], 0)
```

Medido de verdad con bge-m3:

| Comparacion | Similitud |
|---|---:|
| "nalgas" vs "desarrollar las nalgas" | 0.785 |
| "nalgas" vs "gluteo" | 0.529 |
| "nalgas" vs "sentadilla" | 0.492 |
| "nalgas" vs "el cielo es azul" | 0.442 |
| "nalgas" vs "serrato" | 0.433 |

Dos lecciones honestas:
1. **Los valores viven en un rango estrecho (~0.3 a 0.8)**. "nalgas~gluteo" (0.53) no es mucho mas que "nalgas~serrato" (0.43): la senal existe, pero es sutil. Por eso el vector **ordena** bien pero no hay un umbral magico.
2. Aun asi, el ranking funciona: para la pregunta *"que levantamiento con barra sirve para desarrollar las nalgas?"* el fragmento mas cercano de todo el corpus es el de `e09` (Hip thrust con barra), similitud 0.567, aunque el texto de `e09` **nunca dice "nalgas"**.

## De la similitud a "los k mas cercanos"
`sqlite-vec` (una extension de SQLite) guarda los vectores y calcula la **distancia euclidea** (L2) entre ellos. Con vectores de longitud 1 hay una formula directa:

```
similitud_coseno = 1 - distancia^2 / 2
```

Esa es la linea de `fase2/buscar_vector.py` que convierte lo que devuelve SQLite en una similitud legible (el ajuste "umbral" del panel la usa: descarta resultados con similitud menor).
Ejemplo real: la pregunta fuera de corpus *"por que el cielo es azul?"* tiene como mejor fragmento una similitud de **0.329**; las preguntas del corpus rondan **0.5**.
Un umbral de ~0.4 cortaria lo irrelevante, pero el valor por defecto es 0 (sin umbral): primero mira tus datos, luego decide.

## Por que un modelo local (Ollama + bge-m3)
- **Privacidad**: tus documentos no salen de tu maquina para vectorizarse (solo el top-k final viaja al LLM).
- **Coste cero**: vectorizar 5.000 documentos (~5.000 fragmentos) no cuesta dinero, solo ~minutos de CPU/GPU.
- **Multilingue**: bge-m3 entiende espanol e ingles bien.
- Contrapartida: necesitas `ollama serve` arrancado. Si esta caido, indexar y las fases con vectores fallan (ver *Troubleshooting* del README).

El modelo se cambia en `.env` (`RAGPRO_EMBED_MODEL`) o en Ajustes. **Si lo cambias hay que reindexar** (reconstruir el indice guardado): los vectores de modelos distintos no son comparables
(y puede cambiar hasta la dimension: `indexar.py` la mide con un texto de prueba).

Siguiente: [03 · Chunking](03-chunking.md) (que texto exacto se vectoriza).
