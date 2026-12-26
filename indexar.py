"""Indexa los PDF de políticas. Se corre una vez, o cuando cambian los PDF o el modelo.

uv run python indexar.py
"""

from mesa_pedidos import config

if __name__ == "__main__":
    indice = config.reconstruir_indice()
    print(f"Índice guardado en {config.DIR_INDICE} con {indice.index.ntotal} chunks.")
