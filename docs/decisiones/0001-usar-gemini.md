# 0001. Usar Gemini como proveedor del LLM y de los embeddings

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

El sistema usa un LLM para clasificar mensajes, extraer pedidos y responder consultas. También usa un modelo de embeddings para la búsqueda densa. La consigna recomienda la API de OpenAI, pero permite cualquier modelo.

El proyecto parte de `mesa-pedidos`, que ya funciona con Gemini. Con `gemini-3.5-flash-lite` resolvió por la rama correcta los 20 casos del golden set (`evaluacion.json`). Ese resultado es optimista, porque los prompts se ajustaron mirando esos mismos casos.

## Decisión

Usar `gemini-3.5-flash-lite` como LLM y `gemini-embedding-001` para los embeddings.

- **Costo.** Los dos modelos tienen un nivel gratuito. Quien clone el repositorio puede probarlo sin cargar una tarjeta.
- **Evidencia.** Los prompts y los esquemas de salida ya están medidos con estos modelos. Cambiar de proveedor obliga a medir todo de nuevo.

## Alternativa descartada

**OpenAI.** Es la API del curso y la que recomienda la consigna. La descartamos porque obliga a volver a ajustar los prompts, a generar otra vez el índice y a repetir la evaluación, sin un problema concreto que lo justifique.

## Consecuencias

- El nivel gratuito tiene límites de uso. El grafo reintenta los errores de cuota (`REINTENTOS_LLM` en `mesa_pedidos/grafo.py`) y los tests usan un LLM falso.
- En el nivel gratuito, Google usa el contenido enviado para mejorar sus productos. Por eso hay que enmascarar los datos personales antes de llamar al modelo. Con datos reales correspondería usar el nivel pago, que no lo hace.
- Cambiar el modelo de embeddings obliga a generar de nuevo el índice, porque los vectores de dos modelos distintos no son comparables.
- El código todavía depende de las clases de LangChain para Gemini. Los puertos de la arquitectura hexagonal van a aislar esa dependencia en un adaptador.

## Fuentes

- [Precios de la API de Gemini](https://ai.google.dev/gemini-api/docs/pricing), consultados el 2026-12-26: nivel gratuito, nivel pago y uso del contenido.
