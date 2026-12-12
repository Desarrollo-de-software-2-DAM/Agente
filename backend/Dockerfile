FROM python:3.12-slim AS dependencies

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

FROM dependencies AS runtime
COPY agents ./agents
COPY demo_store ./demo_store
COPY documents ./documents
COPY loaders ./loaders
COPY retrieval ./retrieval
COPY scripts ./scripts
COPY utils ./utils
COPY config.py db.py main.py ./

EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/').read()"]

CMD ["sh", "-c", "if [ -n \"${API_ROOT_PATH:-}\" ]; then exec uvicorn main:app --host 0.0.0.0 --port 8000 --root-path \"$API_ROOT_PATH\"; else exec uvicorn main:app --host 0.0.0.0 --port 8000; fi"]

FROM runtime AS test
COPY requirements-dev.txt pytest.ini ./
RUN pip install --no-cache-dir -r requirements-dev.txt
