<p align="center">
  <img src="frontend/public/brand/wordmark-dark.svg" alt="9anounji" width="303">
</p>

# 9anounji — Harvey Spectre

A legal research assistant for Tunisian law, in French and Arabic. Ask a
question, get the answer and the law behind it.

It is a Next.js frontend, a FastAPI modular monolith, and a LangGraph agent
backed by Elasticsearch, PostgreSQL checkpoints and the FreeLLMAPI model gateway.

## Demo

<p align="center">
  <a href="media/9anounji-pitch.mp4">
    <img src="media/9anounji-pitch-poster.jpg" alt="Watch the 9anounji pitch video" width="800">
  </a>
</p>

[Watch the pitch video](media/9anounji-pitch.mp4) (1 min 43 s, 81 MB). It shows a
cited answer, the history of an article, research mode, the PDF library and a
question in Arabic. Recorded on the working application; waiting times are sped up.

## Features

- **Chat with citations** — answers grounded in the Tunisian legal corpus,
  with inline citations and a sources panel.
- **French and Arabic** — ask in either language; Arabic questions also search
  the Arabic edition of the law.
- **Hybrid search** — optional dense vectors (BGE-M3) fused with keyword search,
  falling back to keywords when the model is down.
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
| Models   | Groq and FreeLLMAPI (OpenAI-compatible), BGE-M3 embeddings |
| Observability | Prometheus, Loki, Grafana (`observability/`) |

## Layout

```
frontend/    Next.js app and API proxies
backend/     FastAPI app: api/, services/, ai_engineering/, infrastructure/
dataset2/    Legal corpus datasets and build scripts (data files are gitignored)
observability/  Metrics, logs and dashboards provisioning
docs/        Architecture guide
media/       Pitch video and its poster
```

## Quick start

You need Docker, a PostgreSQL database, a Clerk application and a FreeLLMAPI
endpoint. The prepared corpus files that feed the search index are not in the
repository: until you build an index, legal search finds nothing.

```bash
cp backend/.env.example backend/.env            # PostgreSQL, FreeLLMAPI, Groq
cp frontend/.env.example frontend/.env.local    # Clerk keys
docker compose up -d --build
```

Open http://localhost:3000. The API listens on port 8000.

To run the two applications without Docker, with Elasticsearch already running:

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend, in another terminal
cd frontend
npm install && npm run dev
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md): boundaries, building the indexes, hybrid
  search and the PDF library service.
- [Product](PRODUCT.md) and [design system](DESIGN.md): audience, surfaces and
  visual rules.
- [Diagnostics](observability/README.md): tracing a request through logs and metrics.
- [Contribution rules](AGENTS.md)

## License

The code is under the [MIT License](LICENSE). The frontend template keeps its own
[MIT notice](frontend/LICENSE), and the brand fonts keep
[theirs](frontend/public/brand/noto-license.txt). Tunisian legal texts and
datasets are not covered: they follow the terms of their official sources.

<p align="center">
  <img src="frontend/public/brand/mascot.svg" alt="9anounji mascot" width="96">
</p>
