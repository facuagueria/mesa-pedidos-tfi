"""La API HTTP del sistema."""

from fastapi import FastAPI


def crear_app(clave_configurada: bool) -> FastAPI:
    app = FastAPI(title="mesa-pedidos")

    @app.get("/health")
    def health() -> dict[str, str | bool]:
        """Informa si hay clave de Gemini, nunca cuál es."""
        return {"estado": "ok", "clave_configurada": clave_configurada}

    return app
