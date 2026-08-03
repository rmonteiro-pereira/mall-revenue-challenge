FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-install-project --extra analysis --extra agent
COPY . .
RUN uv sync --frozen --extra analysis --extra agent
ENV PATH="/app/.venv/bin:${PATH}"
CMD ["uvicorn", "shopping_ai.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
