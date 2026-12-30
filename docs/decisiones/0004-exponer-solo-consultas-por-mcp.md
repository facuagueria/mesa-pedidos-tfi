# 0004. Exponer por MCP solo las consultas

- **Estado:** aceptada
- **Fecha:** 2026-12-30

## Contexto

La consigna pide exponer al menos una herramienta como servidor MCP. MCP es un protocolo que le permite a un programa descubrir y usar las herramientas de otro sin conocer su código.

El sistema tiene tres herramientas. Dos consultan datos y una, `registrar_pedido`, guarda pedidos. La aprobación humana de esa escritura la garantiza el grafo y no la herramienta ([ADR 0003](0003-registrar-pedidos-con-aprobacion.md)). Un programa que la llame por fuera del grafo guardaría un pedido que nadie aprobó.

## Decisión

**El servidor ofrece `consultar_producto` y `verificar_credito`.** `crear_servidor` recibe el catálogo y los clientes, pero no `PedidosPort`, así que no tiene con qué escribir. Un test compara la lista exacta de tools y falla si aparece otra.

**El servidor es un adaptador más.** `mesa_pedidos/adapters/servidor_mcp.py` llama a los mismos casos de uso que el grafo y no agrega reglas. `config.py` lo conecta con los datos.

**El transporte es `stdio`.** El cliente abre el servidor como un proceso local y se comunican por la entrada y la salida estándar. No hay un puerto de red que proteger, y eso importa porque `verificar_credito` devuelve datos comerciales de los clientes.

**Todos los argumentos son obligatorios.** El SDK de MCP ignora los argumentos que no conoce. Si `monto_neto` tuviera un valor por defecto de 0, un cliente que mandara `monto` recibiría que el crédito alcanza, calculado sobre 0 pesos. Como es obligatorio, recibe un error que nombra el campo.

**Un SKU o un CUIT que no existe no es un error.** La respuesta trae `encontrado: false`, igual que en el grafo. Los errores quedan para las entradas inválidas, como un CUIT mal formado.

## Alternativas descartadas

- **Exponer `registrar_pedido` marcada como escritura.** La marca es un aviso para el cliente, que puede ignorarla. No reemplaza a la aprobación.
- **Exponer también las preguntas sobre las políticas.** Necesitan la clave de Gemini y el índice, y cada consulta gasta cuota. Sin ellas, el servidor arranca en un clon recién hecho.
- **Publicar las herramientas de LangChain en lugar de los casos de uso.** Ata el servidor a LangChain y obliga a validar los argumentos a mano, porque la API de bajo nivel del SDK no lo hace.
- **Servir MCP por HTTP.** Permite clientes remotos, pero obliga a agregar autenticación. Hoy no hay ninguno.

## Consecuencias

- El servidor funciona sin clave, sin índice y desde cualquier carpeta.
- Si el cliente usa un LLM, los datos que devuelve `verificar_credito` llegan a ese modelo. Este sistema no puede enmascararlos después de responder, así que solo hay que conectar clientes de confianza.
- Nada puede imprimir en la salida estándar antes de `run()`, porque por ahí viaja el protocolo. Una vez que el servidor arranca, el SDK 2.4.1 desvía lo que impriman las tools.
- Los mensajes de validación son los de Pydantic, en inglés. Nombran el campo y la regla que no se cumplió.
- La descripción de cada consulta está escrita dos veces, una para LangChain y otra para MCP. Las reglas no se repiten.

## Fuentes

- [Herramientas en el SDK de Python de MCP](https://py.sdk.modelcontextprotocol.io/servers/tools/), consultado el 2026-12-30: las marcas como `read_only_hint` son avisos y no seguridad.
- [Servidor de bajo nivel](https://py.sdk.modelcontextprotocol.io/advanced/low-level-server/), consultado el 2026-12-30: no valida los argumentos.
