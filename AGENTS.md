# Harvey Spectre

- Read [the architecture guide](docs/ARCHITECTURE.md) before changing backend boundaries. Run Python modules from `backend/` using the existing virtual environment. The root `app/` directory is outside the application.
- Use snake_case module names. Put HTTP handlers and FastAPI dependencies in `api/`, use cases in `services/`, domain types in `models/`, Pydantic contracts in `schemas/`, and SQLAlchemy entities in `db/models/`.
- Keep JSONL access in `repositories/`, pure legal-processing rules in `ai_engineering/legal_rag/`, and drivers and provider clients in `infrastructure/`. Let FastAPI lifespan own shared runtime clients. Offline commands must work without web-service credentials.
- Preserve both Next.js proxies, FastAPI request/response shapes, SSE events, tool names in use, and LangGraph checkpoint keys. Use the canonical imports in the guide for new code.
- Use Clerk for authentication. Keep `/login`, `/signup`, `/sign-in`, and `/sign-up` public. Require a Clerk session for chat and model routes. Treat `publicMetadata.role === "admin"` as administrator access and scope checkpoint thread IDs by Clerk user ID.
- The owner is implementing the new RAG pipeline manually. Implement individual stages only when explicitly requested. Keep the removed PostgreSQL retriever out of the graph. Preserve datasets, segmentation scripts and unrelated working-tree edits.
- Use isolated providers, temporary JSONL files and in-memory checkpoints in automated tests. The opt-in PostgreSQL test writes checkpoints and requires a dedicated test database. Keep secrets out of code, logs and documentation.
- Follow `frontend/AGENTS.md` before editing frontend code.

## Local diagnostics

- For a runtime bug, start with `bash observability/debug.sh --errors` or `bash observability/debug.sh <X-Request-ID>`. The Grafana connector can query Loki UID `harvey-logs` and Prometheus UID `harvey-metrics`. See [the diagnostics guide](observability/README.md).
- Follow the request UUID through proxy, backend and graph events. Use the separate `graph_start.run_id` for LangSmith. A stream can emit an error with HTTP 200 and still end with done. Keep prompts, answers, Clerk IDs, checkpoint keys, secrets and tool payloads out of telemetry.
