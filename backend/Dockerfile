FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Windows checkouts may carry CRLF line endings, which break shell scripts.
RUN sed -i 's/\r$//' /app/entrypoint.sh \
    && useradd --create-home app \
    && mkdir -p /app/staticfiles \
    && chown -R app:app /app

USER app
EXPOSE 8080

ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8080", "--workers", "2", "--timeout-graceful-shutdown", "30"]