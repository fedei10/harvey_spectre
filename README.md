<p align="center">
  <img src="frontend/public/brand/wordmark-dark.svg" alt="9anounji" width="303">
</p>

# 9anounji — Harvey Spectre

A legal research assistant for Tunisian law: a Next.js frontend, a FastAPI
modular monolith, and a LangGraph agent backed by Elasticsearch, PostgreSQL
checkpoints and the FreeLLMAPI model gateway.

## Demo

<p align="center">
  <video src="media/9anounji-pitch.mp4" controls width="800"></video>
</p>

[Watch the pitch video](media/9anounji-pitch.mp4)

## Features

- **Chat with citations** — answers grounded in the Tunisian legal corpus,
  with inline citations and a sources panel.
- **Agent tools** — legal document search, official-source lookup, web page
  fetch, article history tracing and letter drafting.
- **Research mode** — broad questions are split into parallel sub-searches,
  then answered as a structured memo.
- **Citation verification** — every cited claim is checked against its
  passages after the answer streams.
- **Document review** — attach a PDF/DOCX/text file (up to 5 MB) for
  clause-by-clause review against the law.
- **PDF library** — full-text search over official JORT PDFs and statutes.

## Stack

| Layer    | Technology |
|----------|------------|
| Frontend | Next.js, React, Tailwind, Clerk auth |
| Backend  | FastAPI, LangGraph, SQLAlchemy |
| Data     | Elasticsearch, PostgreSQL, Redis |
| Models   | FreeLLMAPI (OpenAI-compatible), Groq fallback |
| Observability | Prometheus, Loki, Grafana (`observability/`) |

## Layout

```
frontend/    Next.js app and API proxies
backend/     FastAPI app: api/, services/, ai_engineering/, infrastructure/
dataset2/    Legal corpus datasets and build scripts (data files are gitignored)
observability/  Metrics, logs and dashboards provisioning
docs/        Architecture guide
```

## Quick start

```bash
# Backend
cd backend
cp .env.example .env   # fill in FreeLLMAPI key and model
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend
cd frontend
cp .env.example .env.local
pnpm install && pnpm dev
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for boundaries and
[AGENTS.md](AGENTS.md) for contribution rules.

<p align="center">
  <img src="frontend/public/brand/mascot.svg" alt="9anounji mascot" width="96">
</p>
