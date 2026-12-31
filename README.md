# Mesa de Pedidos

Desafío 1 de la Diplomatura en IA Engineering (ICARO · UNC · FCEFyN).

Un grafo de LangGraph que procesa la bandeja de entrada de una distribuidora mayorista: clasifica cada mensaje, responde consultas citando las políticas de la empresa, arma pedidos contra el catálogo y el crédito reales, y no guarda ningún pedido hasta que una persona lo aprueba.

El informe de dos carillas está en [INFORME.md](INFORME.md) y los resultados de la medición en [evaluacion.json](evaluacion.json) (híbrida) y [evaluacion_densa.json](evaluacion_densa.json).

## Levantar la API con Docker

Requisito: Docker con Compose 2.24 o posterior. No hace falta una clave para arrancar.

```bash
docker-compose up
```

La API queda en `http://127.0.0.1:8000`, y en `/docs` se pueden probar las rutas desde el navegador. Si el puerto está ocupado, elegí otro con `PUERTO=8001 docker-compose up`.

| Ruta | Qué hace |
|---|---|
| `GET /health` | Dice si la API responde y si tiene clave |
| `POST /mensajes` | Procesa un mensaje. Un pedido aceptable queda en `esperando_aprobacion` |
| `GET /mensajes/{id}` | Muestra el estado del mensaje y lo que hay que aprobar |
| `POST /mensajes/{id}/decision` | Aprueba o rechaza un pedido en espera |
| `GET /pedidos/{id}` | Muestra un pedido guardado |

Para procesar mensajes nuevos, copiá `.env.example` como `.env`, completá `GOOGLE_API_KEY` y volvé a correr `docker-compose up`. Sin clave, un mensaje nuevo recibe un `503` y se retoma cuando lo reenviás con la clave puesta.

Con la clave puesta, este ejemplo envía un pedido, lo aprueba y lo busca:

```bash
curl -X POST http://127.0.0.1:8000/mensajes -H "Content-Type: application/json" \
  -d '{"id": "DEMO-1", "cuit": "30-71455982-2", "texto": "Mandame 100 discos AB-1020 a cuenta corriente"}'
curl http://127.0.0.1:8000/mensajes/DEMO-1
curl -X POST http://127.0.0.1:8000/mensajes/DEMO-1/decision -H "Content-Type: application/json" \
  -d '{"aprobado": true, "comentario": "cliente habitual"}'
curl http://127.0.0.1:8000/pedidos/DEMO-1
```

El pedido pasa de `esperando_aprobacion` a `confirmado`, y la última respuesta trae sus renglones y un total de $346.060. También se puede enviar cualquier línea de `datos/bandeja.jsonl` tal como está.

Los pedidos se guardan en un volumen de Docker y sobreviven a `docker-compose down`. **`docker-compose down -v` los borra.** La primera consulta sobre las políticas crea el índice, así que tarda más que las siguientes.

La API no tiene login, por eso solo se puede usar desde la misma máquina. El [ADR 0005](docs/decisiones/0005-exponer-el-grafo-por-http.md) explica esta y las demás decisiones.

Para comprobar todo el recorrido sin clave, con contenedores reales y un LLM falso:

```bash
uv run python tests/probar_docker.py
```

## Correrlo desde la terminal

Este modo no usa Docker y guarda los pedidos en `artefactos/`, separados de los del contenedor.

Requisitos: [uv](https://docs.astral.sh/uv/) y una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey).

```bash
uv sync                    # crea el entorno e instala las dependencias
cp .env.example .env       # y completar GOOGLE_API_KEY
uv run python indexar.py   # indexa los PDF una sola vez
```

Procesar un mensaje de `datos/bandeja.jsonl`:

```bash
uv run python correr.py MSG-002                         # consulta: responde citando documento y página
uv run python correr.py MSG-009                         # pedido rutinario: espera aprobación, sin alertas
uv run python correr.py MSG-009 --aprobar "comentario"  # lo guarda (aunque se haya cerrado la terminal)
uv run python correr.py MSG-013                         # sin crédito: espera aprobación y muestra la alerta
uv run python correr.py MSG-013 --rechazar "comentario" # no guarda nada
uv run python correr.py MSG-009 --de-nuevo              # borra el checkpoint y reprocesa
```

Los pedidos aprobados quedan en `artefactos/pedidos.sqlite`. Hay uno solo por mensaje: `--de-nuevo` no borra el que ya se guardó ni crea otro.

Medir contra el golden set:

```bash
uv run python evaluar.py              # corre lo que falte y escribe evaluacion.json
uv run python evaluar.py --de-nuevo   # vuelve a correr los 20 casos
```

En los pedidos se miden por separado la rama que eligieron las reglas y si el sistema frenó a esperar a una persona. Los resultados guardados son anteriores a la segunda medición, así que todavía no la incluyen.

Para comparar con la búsqueda solo densa, poné `RETRIEVER=denso` en el `.env` y corré `uv run python evaluar.py --de-nuevo --salida evaluacion_densa.json`.

Tests y lint (también corren solos con los hooks de pre-commit):

```bash
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

Para levantar la API sin Docker: `uv run uvicorn mesa_pedidos.config:crear_api --factory`.

## Estructura

```
mesa_pedidos/
├── domain/       el negocio en Python puro, sin librerías externas
├── application/  casos de uso y puertos: qué necesita la aplicación del exterior
├── adapters/     la tecnología que cumple los puertos
│   ├── datos_csv.py   catálogo y clientes
│   ├── pedidos_sqlite.py  los pedidos aprobados, uno por mensaje
│   ├── indexado.py    PDF → páginas → chunks → embeddings → FAISS en disco
│   ├── retriever.py   BM25 + denso fusionados con Reciprocal Rank Fusion
│   ├── llm.py         prompts, esquemas de salida y Gemini
│   ├── tools.py       las tres herramientas, con la entrada validada
│   ├── servidor_mcp.py  las dos consultas para otros programas
│   ├── api.py         las rutas HTTP sobre el grafo
│   ├── diferidos.py   el LLM y el retriever, creados recién al usarlos
│   ├── estado.py      EstadoPedido (TypedDict + reducer)
│   ├── nodos.py       los 9 nodos y los 3 routers
│   └── grafo.py       el cableado del grafo, RetryPolicy y SqliteSaver
└── config.py     lee el .env y conecta los adaptadores (composition root)
indexar.py        indexa los PDF de políticas
correr.py         procesa un mensaje y maneja la aprobación
preguntar.py      responde una pregunta suelta con el RAG, sin pasar por el grafo
evaluar.py        corre los 20 casos contra el golden set
servidor_mcp.py   levanta el servidor MCP
Dockerfile, docker-compose.yml   la API en un contenedor, con sus datos en un volumen
datos/            PDFs, CSVs, bandeja y golden set de la cátedra
artefactos/       índice FAISS, checkpoints y pedidos (no se versionan)
```

## Herramientas

| Herramienta | Qué hace | Entrada | Salida | Errores |
|---|---|---|---|---|
| `consultar_producto` | Busca un producto del catálogo | `sku` | Precio, IVA, stock y depósito | Si el SKU no existe, `encontrado: false` y los SKU parecidos |
| `verificar_credito` | Consulta la cuenta corriente de un cliente | `cuit`, `monto_neto` | Crédito disponible, mora, estado y si alcanza el crédito | Si el CUIT no existe, `encontrado: false`. Rechaza un monto negativo |
| `registrar_pedido` | **Escribe.** Guarda un pedido aprobado | `mensaje_id`, `cuit`, `forma_pago`, `renglones`, `comentario` | Totales y `nuevo` | Si el mensaje ya tenía un pedido, `nuevo: false` y no lo cambia. Rechaza pedidos sin renglones, cantidades menores a 1, CUIT mal formados y campos de más |

Pydantic valida las entradas. `registrar_pedido` solo se ejecuta después de `aprobacion_humana` ([ADR 0003](docs/decisiones/0003-registrar-pedidos-con-aprobacion.md)).

## Servidor MCP

Otro programa puede usar `consultar_producto` y `verificar_credito` por [MCP](https://modelcontextprotocol.io) sin conocer este código. `registrar_pedido` no se expone, porque la aprobación humana la garantiza el grafo ([ADR 0004](docs/decisiones/0004-exponer-solo-consultas-por-mcp.md)).

El servidor usa los CSV de `datos/` y no necesita clave ni índice. El cliente lo abre como un proceso local y se comunican por `stdio`. En los clientes que se configuran con `mcpServers`, agregá esto con la ruta absoluta del repositorio:

```json
{
  "mcpServers": {
    "mesa-pedidos": {
      "command": "uv",
      "args": ["run", "--directory", "/ruta/a/mesa-pedidos-tfi", "python", "servidor_mcp.py"]
    }
  }
}
```

Si el cliente no encuentra `uv`, poné también su ruta absoluta en `command`.

Las dos consultas son las de la tabla, con dos diferencias: `monto_neto` es obligatorio y un CUIT mal formado se rechaza. Para ver solo el estado de la cuenta, mandá `monto_neto` en 0.

Para probarlo sin configurar un cliente, este test abre el servidor como lo haría otro programa y consulta un producto:

```bash
uv run pytest -q tests/test_servidor_mcp_stdio.py
```

## El grafo

```mermaid
graph TD;
	__start__([start]) --> cargar_cliente;
	cargar_cliente --> clasificar;
	clasificar -. consulta .-> responder_consulta;
	clasificar -. pedido .-> extraer_pedido;
	clasificar -. derivar .-> derivar_humano;
	extraer_pedido --> validar_pedido;
	validar_pedido -. humano .-> aprobacion_humana;
	validar_pedido -. rechazar .-> rechazar_pedido;
	validar_pedido -. derivar .-> derivar_humano;
	aprobacion_humana -. aprueba .-> confirmar_pedido;
	aprobacion_humana -. rechaza .-> rechazar_pedido;
	responder_consulta --> __end__([end]);
	confirmar_pedido --> __end__;
	rechazar_pedido --> __end__;
	derivar_humano --> __end__;
```

Se genera con `uv run python -m mesa_pedidos.adapters.grafo`.

## Stack

Python 3.12 · uv · LangChain y LangGraph 1.x · Gemini (`gemini-3.5-flash-lite` y `gemini-embedding-001`) · FAISS · BM25 (`rank-bm25`) · SQLite · MCP (`mcp` 2.x) · FastAPI · Docker · pytest · ruff · pre-commit.
