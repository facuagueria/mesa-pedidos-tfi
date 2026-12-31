FROM python:3.12-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=never

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-install-project

COPY README.md indexar.py ./
COPY mesa_pedidos/ mesa_pedidos/
COPY datos/ datos/
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked

# El volumen nuevo copia el dueño de esta carpeta: sin el chown, la API no podría escribir.
RUN useradd --uid 1000 app && mkdir artefactos && chown app:app artefactos

ENV PATH="/app/.venv/bin:$PATH"
USER app
EXPOSE 8000

# Un solo proceso: el candado que evita procesar dos veces un mensaje vive en su memoria.
CMD ["uvicorn", "mesa_pedidos.config:crear_api", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
