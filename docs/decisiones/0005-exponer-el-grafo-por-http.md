# 0005. Exponer el grafo por HTTP con FastAPI y Docker

- **Estado:** aceptada
- **Fecha:** 2026-12-30

## Contexto

Hasta ahora un pedido se procesaba con `correr.py`, desde una terminal con uv y la clave de Gemini. La consigna pide un backend en FastAPI y que el proyecto se levante con `docker-compose up`.

Había tres problemas para resolver:

- **El grafo no arrancaba sin clave.** `config.py` creaba el LLM y el retriever al armarlo, y Gemini rechaza una clave vacía.
- **Dos personas pueden decidir a la vez.** En una prueba, 40 pares de aprobación y rechazo se cruzaron sobre el mismo pedido. En los 40, quien rechazó recibió "rechazado" y el pedido se guardó igual.
- **Un contenedor pierde sus archivos cuando se borra**, y un pedido puede esperar días a que alguien lo apruebe.

## Decisión

**La API es un adaptador más.** `mesa_pedidos/adapters/api.py` recibe el grafo ya armado y no agrega reglas. Tampoco recibe `PedidosPort`, sino solo la función que busca un pedido. El único camino para guardar sigue siendo `aprobacion_humana` ([ADR 0003](0003-registrar-pedidos-con-aprobacion.md)). Un test compara la lista exacta de rutas y falla si aparece otra.

**El LLM y el retriever se crean la primera vez que se usan.** Sin clave, la API arranca, muestra los mensajes y permite aprobar los pedidos en espera, porque aprobar no usa el LLM. Un mensaje nuevo recibe un `503` que nombra `GOOGLE_API_KEY` y queda guardado como `incompleto`.

**Repetir una petición es seguro.** El id del mensaje identifica al pedido.

| Petición repetida | Respuesta |
|---|---|
| El mismo mensaje | Retoma lo que falte. Si espera o terminó, devuelve su estado |
| El mismo id con otro contenido | `409`, y queda el primero |
| La misma decisión | `200`, un solo pedido y el primer comentario |
| La decisión contraria | `409`, y queda la primera |

**Hay un candado por mensaje y un solo proceso.** FastAPI atiende las rutas `def` en varios hilos. El candado hace que leer el estado y retomar el grafo sea un solo paso. Vive en la memoria del proceso, así que el contenedor corre con `--workers 1`.

**Los datos viven en un volumen de Docker.** `artefactos/` guarda los checkpoints, los pedidos y el índice. Los checkpoints usan SQLite en modo WAL, que pide que todos los procesos estén en la misma máquina.

**La API se publica solo en `127.0.0.1`.** No tiene login, y quien llegue a ella puede aprobar pedidos.

## Alternativas descartadas

- **Exigir la clave al arrancar.** El error se ve antes, pero quien clone el repositorio no podría levantar nada sin una clave.
- **Incluir un LLM falso en el sistema para mostrarlo sin clave.** Respondería datos inventados que parecen reales. El LLM falso queda en `tests/`.
- **Montar `artefactos/` como una carpeta de la PC.** Permite abrir las bases desde afuera, pero `correr.py` en Windows y el contenedor usarían los mismos archivos desde dos sistemas distintos.
- **Guardar el candado en la base.** Permite varios procesos, pero hoy uno alcanza.

## Consecuencias

- Para publicar la API en una red hay que agregar autenticación. Hoy tampoco queda registrado quién aprobó cada pedido.
- `correr.py` y el contenedor no comparten pedidos, porque cada uno tiene sus archivos.
- `docker-compose down` conserva los pedidos. `docker-compose down -v` los borra.
- Si Gemini no responde, la petición espera los reintentos del grafo, al menos 15 segundos, antes del `503`.
- La clave se lee al arrancar. Para cambiarla hay que recrear el contenedor.
- El `.env` opcional necesita Docker Compose 2.24 o posterior.

## Fuentes

- [Concurrencia en FastAPI](https://fastapi.tiangolo.com/async/), consultado el 2026-12-30: las rutas `def` corren en un grupo de hilos.
- [Modo WAL de SQLite](https://www.sqlite.org/wal.html), consultado el 2026-12-30: todos los procesos tienen que estar en la misma máquina.
- [Variables de entorno en Docker Compose](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/), consultado el 2026-12-30: `required: false` existe desde la versión 2.24.0.
- [uv en Docker](https://docs.astral.sh/uv/guides/integration/docker/), consultado el 2026-12-30: instalar las dependencias en una capa aparte.
