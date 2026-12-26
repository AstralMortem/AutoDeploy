FROM python:3.12-slim

WORKDIR /app

# Install deps first for layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000

# `opentelemetry-instrument` wraps uvicorn and auto-instruments FastAPI, logging,
# and outbound HTTP. All exporter behaviour is driven by the OTEL_* env vars
# that AutoDeploy sets. If the OTLP endpoint (Alloy) is unreachable the SDK just
# logs export warnings in the background — the app keeps serving.
CMD ["opentelemetry-instrument", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
