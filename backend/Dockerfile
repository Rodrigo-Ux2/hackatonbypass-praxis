FROM python:3.12-slim

# LightGBM requiere el runtime OpenMP.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .

EXPOSE 8000
CMD ["uv", "run", "--no-dev", "uvicorn", "plataforma.app:app", "--host", "0.0.0.0", "--port", "8000"]
