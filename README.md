# ChatGPT Clone

A self-hosted, full-stack AI chat application inspired by ChatGPT. It includes streaming model responses, conversation management, document-based retrieval-augmented generation (RAG), JWT authentication, usage analytics, and Docker-based deployment.

## Features

- **Streaming chat** - responses use Server-Sent Events for real-time token updates
- **Multiple conversations** - create, rename, and delete independent chats
- **Custom instructions** - give each conversation its own system prompt
- **Document chat** - upload TXT, Markdown, or PDF files and ask questions about them
- **Semantic search** - pgvector and FastEmbed retrieve relevant document chunks
- **Source citations** - responses identify the documents and chunks used
- **JWT authentication** - registration, login, refresh, logout, and protected APIs
- **Usage dashboard** - track token usage, latency, time to first token, and model usage
- **Resilience and limits** - rate limiting, concurrent-stream limits, cancellation handling, stale-stream recovery, and prompt sanitization
- **OpenAI-compatible model support** - designed for vLLM, with configurable model entries

## Tech Stack

| Area | Technology |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| Backend | Django 6, Django REST Framework, ASGI/Uvicorn |
| Database | PostgreSQL 16 with pgvector |
| Cache and limits | Redis |
| Model serving | vLLM with an OpenAI-compatible API |
| Embeddings | FastEmbed (`BAAI/bge-small-en-v1.5`) |
| Proxy | Nginx |
| Deployment | Docker Compose |

## Architecture

```mermaid
flowchart LR
    U[Browser] --> N[Nginx]
    N --> F[Next.js]
    N --> B[Django REST API]
    B --> P[(PostgreSQL + pgvector)]
    B --> R[(Redis)]
    B --> V[vLLM]
    B --> E[FastEmbed]
    E --> P
```

The frontend communicates with the Django API through Nginx. Chat responses are streamed through SSE, while document text is extracted, chunked, embedded, stored in PostgreSQL, and retrieved only for relevant conversations.

## Requirements

- Docker Desktop or Docker Engine with Docker Compose
- NVIDIA GPU for the included vLLM service
- NVIDIA Container Toolkit
- At least 8 GB of available GPU memory is recommended for the default Qwen 1.5B model

The application can also be run without the Docker vLLM profile if a separate OpenAI-compatible model server is configured.

## Quick Start

### 1. Create the environment file

Copy the example and replace the placeholders:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Generate a Django secret key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Set your database credentials and LLM API key in `.env`. For local development, the example values can be used as a starting point.

### 2. Start the full stack

```bash
docker compose --profile app up --build -d
```

Open:

- Application: http://localhost:8088
- Django admin: http://localhost:8088/admin/
- Health check: http://localhost:8088/api/v1/health/

The first startup can take several minutes because vLLM downloads the model and the backend Docker image downloads and caches the embedding model.

### 3. Create an account

Open the application and register through the sign-up page.

To stop the application:

```bash
docker compose --profile app down
```

To remove the database and model caches too:

```bash
docker compose --profile app down -v
```

## Environment Variables

Required variables:

```env
DJANGO_SECRET_KEY=replace-with-a-long-random-value
POSTGRES_DB=chat
POSTGRES_USER=chat
POSTGRES_PASSWORD=replace-with-a-secure-password
LLM_API_KEY=replace-with-a-secret-api-key
```

Optional settings include:

| Variable | Purpose | Default |
| --- | --- | --- |
| `DJANGO_DEBUG` | Django debug mode | `False` |
| `JWT_ACCESS_MINUTES` | Access-token lifetime | `15` |
| `JWT_REFRESH_DAYS` | Refresh-token lifetime | `7` |
| `RATE_LIMIT_MESSAGES_PER_MINUTE` | Per-user message limit | `10` |
| `RATE_LIMIT_MESSAGES_PER_DAY` | Per-user daily message limit | `300` |
| `MAX_CONCURRENT_STREAMS` | Concurrent streams per user | `2` |
| `MAX_CONVERSATIONS_PER_USER` | Maximum saved conversations | `200` |
| `RAG_UPLOADS_PER_HOUR` | Document uploads per hour | `20` |

See `.env.example` for the complete application configuration.

## Development

Start PostgreSQL and Redis:

```bash
docker compose up -d db redis
```

Start the Django backend:

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py seed_models
uvicorn config.asgi:application --reload --port 8080
```

Start the Next.js frontend:

```bash
cd frontend
npm install
npm run dev
```

The frontend runs at http://localhost:3000 and the backend at http://localhost:8080.

## Testing

Backend tests:

```bash
cd backend
python manage.py test
```

Frontend lint and production build:

```bash
cd frontend
npm run lint
npm run build
```

Docker environment:

```bash
docker compose --profile app exec backend python manage.py test
```

## API Overview

| Endpoint | Purpose |
| --- | --- |
| `POST /api/v1/auth/register/` | Register an account |
| `POST /api/v1/auth/login/` | Obtain JWT tokens |
| `POST /api/v1/auth/refresh/` | Refresh an access token |
| `GET /api/v1/conversations/` | List conversations |
| `POST /api/v1/conversations/` | Create a conversation |
| `POST /api/v1/conversations/{id}/stream/` | Stream a model response |
| `GET /api/v1/conversations/{id}/documents/` | List uploaded documents |
| `POST /api/v1/conversations/{id}/documents/` | Upload a document |
| `GET /api/v1/usage/summary/` | Retrieve usage statistics |

## RAG Behavior

Uploaded documents are:

1. Limited to 5 MB and supported as TXT, Markdown, or PDF
2. Extracted and cleaned
3. Split into overlapping chunks
4. Converted into 384-dimensional embeddings
5. Retrieved by cosine distance for the current conversation
6. Added to the model prompt with source identifiers

Retrieved document content is treated as untrusted data. Prompt sanitization and document fencing help prevent uploaded text from overriding system instructions.

## Project Structure

```text
backend/
  apps/
    accounts/   # registration and JWT authentication
    chat/       # conversations, streaming, limits, usage
    rag/        # document ingestion and retrieval
    core/       # shared API functionality
  config/       # Django settings and routing
frontend/
  src/
    app/        # Next.js routes
    components/ # chat, sidebar, auth, and document UI
    hooks/      # streaming and model hooks
    lib/        # API and SSE utilities
docker-compose.yml
nginx/default.conf
```

## Production Notes

- Generate unique secrets and database credentials.
- Use HTTPS and set `DJANGO_HTTPS=True` behind a TLS proxy.
- Configure `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` for your domain.
- Add persistent storage and backups for PostgreSQL.
- Run vLLM on a host with sufficient VRAM.
- Review rate limits and upload limits before exposing the app publicly.

## License

This project is licensed under the [MIT License](LICENSE).
