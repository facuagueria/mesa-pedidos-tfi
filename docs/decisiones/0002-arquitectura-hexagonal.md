# 0002. Separar el negocio de la tecnología con puertos y adaptadores

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

En `mesa-pedidos`, las reglas comerciales vivían dentro de un nodo de LangGraph que además leía los datos con tools de LangChain. Para probar un descuento había que tener los CSV y las librerías. Para cambiar los CSV por una base había que tocar el mismo archivo que decide si un pedido se aprueba.

## Decisión

Dividir el paquete en tres capas. Las dependencias apuntan siempre hacia adentro.

| Capa | Qué contiene | Qué puede importar |
|---|---|---|
| `domain/` | Modelos y reglas del negocio | Python estándar |
| `application/` | Casos de uso y puertos | Python estándar y `domain/` |
| `adapters/` | La tecnología: CSV, FAISS, BM25, LangChain, LangGraph y Gemini | Todo, menos `config.py` |

- **Los puertos son `Protocol`.** Un adaptador cumple un puerto si tiene los mismos métodos, sin heredar de nada. Así los tests usan clases en memoria.
- **Un test vigila la regla.** `tests/test_arquitectura.py` falla si `domain/` o `application/` importan algo que no les corresponde, o si un adaptador importa `config.py`.
- **`config.py` es el composition root.** Es el único lugar que lee el `.env`, elige los adaptadores y los conecta. Los adaptadores reciben rutas y modelos como parámetros.
- **Las validaciones de entrada quedan en el borde.** Pydantic revisa los argumentos en las tools, y el dominio trabaja con datos ya convertidos.

## Alternativa descartada

**Usar las interfaces de LangChain como puertos.** `BaseRetriever` y `BaseChatModel` ya permiten cambiar la implementación, y evitan escribir puertos propios. La descartamos porque la aplicación seguiría dependiendo de LangChain: un cambio en esa librería llegaría hasta los casos de uso.

## Consecuencias

- Las reglas y los casos de uso se prueban sin red, sin clave y sin archivos.
- Pasar de los CSV a una base es escribir otro adaptador.
- Hay más archivos, y algunos datos se convierten al cruzar una capa. El estado del grafo, por ejemplo, guarda `dict` y no modelos del dominio.
- Los prompts quedan en el adaptador del LLM, porque están ajustados a un modelo. `LLMPort` describe tareas del negocio (clasificar, extraer un pedido, responder) y no una llamada genérica a un chat.
