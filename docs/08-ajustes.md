# 08 · Ajustes: cada parametro del panel y su efecto real

> Antes de leer: [03](03-chunking.md) y [05](05-hibrido-rrf-candidatos.md). Se abren con el boton **Ajustes** de la UI (panel lateral).

Se guardan en `ajustes.json` (ignorado por git). Los valores por defecto viven en `comun.AJUSTES`; cada campo del panel muestra su **defecto**, se resalta si es distinto, y "Restaurar" lo devuelve.
Los scripts de las fases reciben los ajustes como un dict (`aj`) con esos valores por defecto: sin la UI funcionan igual.
**Reindexar** = reconstruir el `.sqlite` (cuesta una vez; no se paga por pregunta).

| Ajuste | Defecto | Efecto real | Reindexar? |
|---|---:|---|:---:|
| **TOP_K** (`top_k`) | 4 | Cuantos fragmentos recibe el LLM. Mas = mas tokens (coste) y mas ruido, pero menos riesgo de dejar fuera el correcto. Prueba real con 4 documentos propios: con `top_k` = 1 una pregunta que necesita dos documentos contesta solo la mitad ("...NO ENCONTRADO" para el otro dato, 176 tokens); con 4 responde las dos (377 tokens). | no |
| **Candidatos** (`candidatos`) | 20 | Cuantos resultados pide **cada buscador al hibrido** antes de mezclar. Mas = el RRF tiene mas de donde elegir. Vector y palabras solos usan `top_k`, no esto ([05](05-hibrido-rrf-candidatos.md)). | no |
| **Constante RRF** (`rrf`) | 60 | Suaviza la fusion: alta = pesan casi igual todas las posiciones; baja = pesa mucho ser el primero. | no |
| **Umbral de similitud** (`umbral`) | 0 (sin umbral) | El vector descarta fragmentos con similitud coseno menor (0 a 1). Util para que una pregunta fuera de corpus no traiga basura. Tipicamente las preguntas buenas rondan 0.5 y las irrelevantes 0.33 ([02](02-embeddings.md)). Con umbral alto puede que el vector no devuelva nada: el modelo recibe `(sin resultados)`. | no |
| **Tamano de fragmento** (`fragmento`) | 350 | Caracteres maximos por fragmento. Pequeno = mas preciso pero con menos contexto y mas fragmentos; grande = al reves. Prueba: 350 daban 4 fragmentos con 4 documentos cortos, 100 dieron 13. | **si** |
| **Solape** (`solape`) | 0 | Caracteres de la ultima frase que se repiten en el fragmento siguiente. Evita cortar una idea en el borde; a costa de mas texto repetido. | **si** |
| **Modelo LLM** (`modelo_llm`) | el de `.env` | El que redacta la respuesta. Cambia calidad, velocidad y precio (el precio de `comun.py` esta fijo: el coste mostrado es una estimacion con esa tarifa). | no |
| **Modelo de embeddings** (`modelo_emb`) | el de `.env` | El que vectoriza (en Ollama; hay que haberlo bajado con `ollama pull`). Cambiarlo invalida los vectores existentes. | **si** |
| **Temperatura** (`temperatura`) | 0.2 | Aleatoriedad del modelo. 0 = respuestas casi identicas entre corridas; alto = mas variadas (y mas ±1 en la evaluacion). | no |
| **Ventana maxima** (`ventana`) | 128000 | Tokens maximos de contexto para la fase 1A. Si el corpus estimado (caracteres / 4) la supera, 1A dice **no cabe** y no llama al modelo. Ponla a 1000 y veras que 1A no cabe ni con 24 documentos (~2.700 tokens). | no |
| **Prompt de sistema** (`sistema`) | "Responde en espanol, en menos de 60 palabras, usando SOLO el contexto. Cita el id ... Si el contexto no alcanza, di NO ENCONTRADO." | Las instrucciones fijas del modelo. Prueba real: cambiarlo a "Responde SOLO con una palabra o numero, sin citar ids." dio la respuesta `23` (sin citas: ademas rompe la medicion de acierto, que busca el id). | no |

## Aviso de "indice desactualizado"
Al cambiar fragmento, solape o modelo de embeddings (o subir/borrar documentos) el `.sqlite` ya no corresponde a lo que pides: la UI muestra **Indice desactualizado: reindexa** y el panel avisa.
Tambien se detecta si cambias el corpus (otro N, otros documentos). El boton es **Reindexar**; el progreso (n/total fragmentos y segundos) se ve en la barra.

## Como se aplican
`servidor.py` lee `ajustes.json` en **cada peticion** (no hay que reiniciar) y pasa el dict a `responder(...)`. Los valores se validan y convierten al tipo del defecto (`guardar_ajustes`): numeros a numero, texto a texto, y `top_k`, `candidatos`, `fragmento`, `ventana`, `rrf` deben ser >= 1.
Siguiente: [09 · Glosario](09-glosario.md).
