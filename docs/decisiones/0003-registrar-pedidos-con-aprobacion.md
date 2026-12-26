# 0003. Guardar pedidos en SQLite solo con aprobación humana

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

Hasta ahora el sistema decidía sobre los pedidos, pero no los guardaba. Los rutinarios se confirmaban solos y los que rompían una regla esperaban a una persona. La consigna pide confirmación humana antes de toda acción que escriba, y guardar un pedido es la primera.

LangGraph repite un nodo cuando el proceso se corta antes de guardar su checkpoint. Si el nodo ya había escrito el pedido, lo escribe otra vez al retomar.

## Decisión

**Todos los pedidos aceptables esperan a una persona.** `validar_pedido` ya no lleva a `confirmar_pedido`. El único camino hacia la escritura pasa por `aprobacion_humana`, y un test falla si alguien agrega otro. La respuesta tiene que ser `True` o `False`: un texto como `"no"` se rechaza y el pedido sigue esperando.

**Hay un solo pedido por mensaje.** `mensaje_id` es la clave primaria y el adaptador usa `ON CONFLICT (mensaje_id) DO NOTHING`. Repetir la escritura no cambia nada. Si alguien reprocesa el mensaje y cambia el contenido, queda el primer pedido y el sistema avisa que ya existía.

**La escritura va detrás de `PedidosPort`.** El adaptador `PedidosSqlite` usa `artefactos/pedidos.sqlite`, un archivo distinto al de los checkpoints. Los checkpoints son el estado interno de LangGraph y se pueden borrar para empezar de cero. Los pedidos son datos de la empresa y no se pueden regenerar.

**Se guarda lo que la persona vio.** Los renglones salen de la validación que se mostró al pedir la aprobación. Los totales no se guardan ni se reciben, porque `PedidoConfirmado` los calcula a partir de los renglones.

## Alternativas descartadas

- **Pedir aprobación solo cuando se rompe una regla.** Es más rápido para el equipo comercial, pero guarda pedidos sin que nadie los confirme.
- **Buscar el pedido y guardarlo si no existe.** Dos procesos pueden buscar a la vez y guardar los dos. Con la clave primaria, la base resuelve el empate.
- **Una tabla de renglones aparte.** Facilita las consultas por producto, pero hoy nadie las hace. Con los renglones en JSON, cada pedido es una sola escritura.

## Consecuencias

- Una persona tiene que aprobar también los pedidos rutinarios. En la bandeja son 4 de 9.
- Corregir un pedido ya guardado necesita una acción nueva, que todavía no existe.
- `registrar_pedido` no controla la aprobación por su cuenta: lo garantiza el grafo. Por eso el servidor MCP no la tiene que exponer.
- `evaluar.py` mide por separado la rama que eligieron las reglas y si el pedido frenó. Así el golden set no cambia, y un error en las reglas no queda escondido porque todos frenan.
