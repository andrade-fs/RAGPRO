# 13 · Demo 2: corpus realista

> Antes de leer: [03](03-chunking.md) y [07](07-medir-y-evaluar.md). Esta guia explica el segundo corpus del repo, `data/demo2/`, y que se espera que se note distinto frente al sintetico.

## Que es y por que existe
El corpus **Demo** (N = 24 / 500 / 5000) se inventa: los 24 documentos son una frase o dos, y el relleno hasta 500 o 5000 son frases mezcladas con semilla fija. Sirve para ver **como escala**, pero el texto es corto, limpio y sin redundancia: no se parece a un documento real.

**Demo 2** es el otro extremo: **37 documentos fijos**, del mismo dominio (ejercicio y fitness) para poder **reutilizar las mismas preguntas de prueba**, pero con texto de verdad: 1.200 a 3.000 caracteres cada uno (varios parrafos), con ruido, redundancia y datos que se contradicen. Son ~52.000 caracteres (~13.000 tokens) y **192 fragmentos** con el troceo por defecto (350 caracteres), frente a los 24-30 fragmentos del corpus demo de 24 documentos.

## De donde salen los documentos (decision)
**Estan escritos a mano**, no copiados de la web ni generados con plantillas. Se probo mentalmente el camino "contenido real de dominio publico" y se descarto por tres razones:
1. Depender de red para clonar el repo y la demo en una charla es un riesgo (y el repo no admite dependencias nuevas).
2. Las guias de fitness "libres" estan casi todas en ingles y con licencias dudosas (CC-BY-NC, "todos los derechos reservados" en la letra pequena); citarlas bien exigiria revisar cada una.
3. Necesitamos **controlar** que hay ruido, que hay una contradiccion y donde esta enterrada la respuesta: eso no se puede garantizar con un texto ajeno.

Cada documento acaba con la linea `Fuente: redaccion propia para la demo 2`, y el contenido sigue criterios habituales de entrenamiento (no es consejo medico ni un manual). Los ids de los documentos que usan las preguntas de siempre (`e08`, `e09`, `r01`, `r04`, `r05`, `n06`) se conservan, asi que `comparar.py` y los chips del frontal funcionan igual.

## Lo que lleva a proposito (para contarlo en la charla)
| Que | Donde | Para que sirve |
|---|---|---|
| **Redundancia** | `e01` (ficha de la sala) y `e13` (guia del entrenador) describen la misma sentadilla; `n01` (2019) y `n07` (resumen 2024) repiten la proteina; `n05` y `n09` repiten la creatina | El top-k se llena de fragmentos casi iguales de dos documentos |
| **Contradiccion / desactualizado** | Proteina: `n01` (2019) dice 1,2-1,6 g/kg, `n07` (2024) dice 1,6-2,2. Creatina: `n05` (2020) recomienda "fase de carga" de 20 g, `n09` (2024) dice que no hace falta. Aforo de la sala: `b02` (2021) dice 25 personas, `b01` (2024) dice 18. Descanso en sentadilla: `e13` cuatro series de 8-12 con 90 s, `e01` tres a cinco de 5-8 con 2-3 min. Descanso en fuerza: `r02` dice 3 min, `e03` dice 2 | Ningun buscador sabe cual es el vigente: solo la fecha `Actualizado:` del propio texto lo dice |
| **Ruido / secciones irrelevantes** | `b01` mezcla horarios, obras, parking y clases con la normativa; `f01` es una lista de preguntas de socios; `e13` termina con cookies y enlaces; `e05` y `e04` mencionan pilas en libras y mancuernas de sala | Fragmentos que cuelan palabras de la pregunta sin responderla |
| **Respuesta enterrada** | `g01` (3.000 caracteres, 9 parrafos): la formula de Epley esta en el **parrafo 5** | El troceo importa: la respuesta cae en dos fragmentos |
| **Distractor** | `g02` (tests de condicion fisica) habla de "maximo" y "repeticiones" sin ser la respuesta | Un buscador flojo cita `g02` |

Se respetan los mismos temas que el relleno del corpus demo excluye (`glute`, `dolor`, `recuper`, `kettlebell`, `burpee`, `serrato`, `goblet`, `volumen`, `descarga`): solo aparecen en los seis documentos de las preguntas de siempre (`e08`, `e09`, `r01`, `r04`, `r05`, `n06`). El resto de documentos usa otras palabras, para que los documentos de relleno no compitan injustamente con la respuesta correcta.

## Las preguntas
Las 6 de siempre (ver [07](07-medir-y-evaluar.md)) mas dos que solo tienen sentido con documentos densos (en `comparar.py` van en `PREGUNTAS_DEMO2`, y son chips en el frontal cuando eliges Demo 2):
- *"como puedo estimar cuanto levantaria en una sola repeticion sin hacer el maximo real?"* -> `g01` (la respuesta esta en el parrafo 5 de un documento largo).
- *"cuantas personas caben a la vez en la sala de peso libre?"* -> `b01` (hay un documento antiguo, `b02`, que dice otra cifra: el vigente es `b01`). Cuenta como acierto si cita `b01`; un modelo que cite solo `b02` falla sin saberlo.
La pregunta fuera de corpus (*"cielo azul"*) sigue funcionando.

## Como se usa
- **Frontal:** selector *Corpus* -> **Demo 2 (realista)**. El selector de N se oculta (el corpus es fijo) y se muestra una nota. Si no hay las tablas `demo2_*` de `index/ragpro.sqlite`, boton **Indexar** (~190 fragmentos, unos segundos). Mismo codigo que el resto: `servidor.py` solo anade una fuente mas (`demo2`) a `corpus_de()`, `firma()` y `ruta_indice()`.
- **Consola:** `.venv/bin/python comparar.py demo2` (los 6 enfoques, 8 preguntas; indexa solo la primera vez). `.venv/bin/python comparar.py rlm demo2` solo RLM.
- **Cargador:** `comun.cargar_demo2()` lee `data/demo2/*.md`; es `cargar_subidos()` con otra carpeta: id = nombre del archivo, titulo = primera linea.

## Que se espera que se note distinto frente al sintetico
Numeros medidos en el [README](../README.md#demo-2-corpus-realista). Lo que se espera (y lo que paso de verdad):
1. **El coste de pegar todo (1A)** con solo 37 documentos ya pasa de unos 14.000 tokens por pregunta: los documentos reales pesan ~10 veces mas que los de 24 palabras. El corpus demo de 24 documentos queda en ~2.700 (README): ~5 veces mas, con 37 documentos en vez de 24.
2. **El indice de palabras (1B y FTS5) falla con sinonimos igual que a N = 500**, pero aqui con solo 37 documentos: el problema no es el numero de documentos sino la **cantidad de texto** que compite.
3. **Mas ruido en el top-k**: aparecen fragmentos de documentos que no responden (`g01`, `r06`, `b02`...) en las listas, y a veces dos fragmentos del mismo documento ocupan 2-3 de los 4 puestos.
4. **Los fragmentos importan**: la formula de Epley de `g01` empieza en un fragmento y acaba en otro (el parrafo 5 se corta con `fragmento = 350`). Hipotesis a probar en directo: con `fragmento` = 1200 en Ajustes y reindexando, `g01` deberia entrar entero. No esta medido.
5. **La contradiccion es invisible para la busqueda**: en la pregunta del aforo el top-4 trae fragmentos de `b01` **y** de `b02` (en la medicion, hasta 3 de 4 son de `b02`, el viejo). Decidir cual manda es cosa del modelo; en las pruebas lo resolvio bien (ver abajo).

## Resultado medido (`python comparar.py demo2`, una corrida real)
8 preguntas (las 6 de siempre + las 2 densas); medias por pregunta; el coste es el de las 8. RLM, 2 ejecuciones por pregunta (acierto sobre 16).

| Enfoque | tokens entrada | ms | coste (8 preg) | acierto |
|---|---:|---:|---:|:---:|
| a) todo en el prompt | 14.691 | 3.913 | $0.0335 | 8/8 |
| b) indice local | 1.898 | 3.962 | $0.0048 | 6/8 |
| c) solo vectores | 465 | 3.134 | $0.0015 | 8/8 |
| d) solo lexico | 471 | 3.618 | $0.0015 | 5/8 |
| e) hibrido | 466 | 3.364 | $0.0015 | 8/8 |
| f) RLM | 5.766 (+502 salida) | 14.210 | $0.0146 | 15/16 (4,6 iteraciones, 0 sub-llamadas) |

**Que cambia frente al sintetico** (comparese con la tabla del README):
- **1A cuesta 14.691 tokens con 37 documentos** (~5 veces los 2.693 de N = 24, ~35 % de los 41.658 de N = 500): lo que pesa es el texto, no el numero de documentos. Con documentos reales, "pegar todo" deja de ser razonable mucho antes.
- **1B y FTS5 vuelven a fallar los sinonimos**, como a N = 500, pero con 37 documentos (lexico 5/8, indice local 6/8). Con el corpus sintetico de 24 acertaban 6/6. Determinista (sin LLM), el top-4 del lexico **no contiene** `e09`, `r05` ni `n06`: justo las tres preguntas con sinonimos.
- **El vector sube**: 8/8 aqui frente a 5/6 con N = 500 sintetico. Los documentos largos dan al embedding mas contexto por fragmento, y las preguntas acaban mas cerca del texto que las responde. El hibrido, igual: 8/8.
- **Mas ruido en el top-4**: fragmentos de `g01`, `r06`, `r07`, `e13`, `b02` entran sin responder, y un mismo documento puede ocupar 3 o 4 puestos (vector, `e09`: cuatro de cuatro fragmentos).
- **La pregunta enterrada (`g01`) la aciertan todos los enfoques**, incluido el lexico (la pregunta comparte palabras: "repeticion", "maximo"). No hace falta un trocear perfecto para este texto; el efecto se ve mejor en los fragmentos que entran, no en el acierto.
- **Contradiccion (`b01` frente a `b02`)**: pegando todo, el modelo cito solo `b01` (14.692 tokens); con vector, lexico e hibrido (466 tokens) **cito los dos y señalo la discrepancia** ("[b01] 18, [b02] (2021) 25"). Bien resuelto, pero por el modelo: la busqueda trajo los dos.
- **RLM** (5.766 tokens, 14 s): 15/16, 0 sub-llamadas (el modelo busca con `re`, igual que en el corpus sintetico). Gasta menos que 1A pero ~12 veces mas que el hibrido, y la unica ventaja (no necesitar indice) aqui no pesa.
- **Sorpresa**: la ventaja del hibrido sobre el resto casi desaparece con 8 preguntas porque el vector acierta todas; el patron "cada buscador falla donde el otro acierta" del corpus sintetico no se ve en el acierto, solo en que el lexico pierde los sinonimos. Con solo 8 preguntas y ±1 de ruido del LLM, no hay que concluir mas.

## Limites
Son 37 documentos escritos por una persona (o una IA a peticion de una): es "muy realista", no real. 8 preguntas no son un benchmark. Una version futura podria cargar textos de dominio publico en `data/demo2/` sin tocar codigo: basta con soltar `.md` en la carpeta y reindexar.
