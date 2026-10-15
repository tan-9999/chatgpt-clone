FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE=/opt/fastembed

WORKDIR /app

RUN useradd --create-home app \
    && mkdir -p /app/staticfiles /opt/fastembed \
    && chown -R app:app /app /opt/fastembed

COPY requirements.txt .
RUN pip install -r requirements.txt

# Bake the embedding model into the image so uploads never wait on a download.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/fastembed')" \
    && chown -R app:app /opt/fastembed

COPY --chown=app:app . .

# Windows checkouts may carry CRLF line endings, which break shell scripts.
RUN sed -i 's/\r$//' /app/entrypoint.sh

USER app
EXPOSE 8080

ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8080", "--workers", "2", "--timeout-graceful-shutdown", "30"]