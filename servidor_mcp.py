"""Levanta el servidor MCP con las consultas de productos y crédito, sin clave de API.

uv run python servidor_mcp.py

Queda esperando a un cliente en stdin/stdout.
"""

from mesa_pedidos import config

if __name__ == "__main__":
    config.crear_servidor_mcp().run()
