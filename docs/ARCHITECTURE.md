# Harvey Spectre architecture

Harvey Spectre is a Next.js frontend and a FastAPI modular monolith. Clerk authenticates users in Next.js and forwards a session token to FastAPI. The API, conversation service and LangGraph agent share a process. Offline commands import the same legal contracts as the backend. Their invocation is independent of the web server. The previous PostgreSQL legal retriever and indexer have been retired. The agent tool registry is injected at startup and contains Elasticsearch legal search plus public web search through FreeLLMAPI.

## Current deployment

```mermaid
flowchart LR
    B[Browser] --> C[Clerk]
    C --> N[Next.js server]
    N -->|HTTP JSON, SSE and Clerk token| F[FastAPI]
    F -->|in process| G[Conversation service and LangGraph]
    G -->|OpenAI-compatible HTTP| L[FreeLLM provider]
    G -->|POST /v1/search| L
    G -->|thread checkpoints| P[(PostgreSQL)]
    F -->|health| E[(Elasticsearch)]
    F -->|diagnostics| R[(Redis)]
    F -->|diagnostics| C[Groq and CodeCraft]
    CLI[Offline audit commands] --> J[(Legal JSONL)]
    I[Index setup and analyzer commands] --> E
```

Compose defines Elasticsearch on loopback with a named data volume. The repository supplies a Next.js start command and a FastAPI entry point. The backend Dockerfile is empty. PostgreSQL, Redis and the model endpoint are configured externally. The Neon sample function and the AgentQL/Playwright scaffold do not participate in chat.

The browser uses `/api/chat` and `/api/models`. `proxy.ts` makes Clerk session data available to Next.js. Pages and route handlers enforce access where protected data is used, while `/login`, `/signup`, `/sign-in`, and `/sign-up` remain public. The Next.js routes obtain a session token and use `BACKEND_URL` to reach `POST /v1/chat/stream` and `GET /v1/models`. FastAPI validates that token through the fixed `AUTH_ORIGIN`. Next.js verifies the token on every request but remembers the user's role for 60 seconds (`lib/session.ts`), so a removed administrator or deleted user can keep access for up to a minute. FastAPI also supports `POST /v1/chat` for a JSON reply. The streaming route emits `start`, `tool_start`, `tool_result`, `delta`, optional `replace` and `error`, and `done` frames. `replace` carries the whole reply so far: it withdraws the text of a model attempt that failed, or swaps an answer that mixed languages or cited no passage for its rewrite (`nodes/verify.py`). The UI renders tool inputs and results with AI Elements while the final answer continues streaming. The proxy forwards bytes and cancellation. Existing root and health endpoints retain their paths.

## Directory structure

Canonical implementation paths and operational entry points are shown below. The migration inventory identifies compatibility exports.

```text
AGENTS.md
docs/ARCHITECTURE.md
docker-compose.yml
frontend/
  app/api/{chat,models}/route.ts
  components/  hooks/  lib/  tests/
backend/
  app/
    main.py
    api/{dependencies,system}.py
    api/v1/{chatbot,health}.py
    services/{chat,chat_errors}.py
    models/ingestion.py
    schemas/{chat,legal_segment}.py
    repositories/legal_segments.py
    ai_engineering/
      agent/{graph,state,init_checkpoints}.py
      agent/nodes/{llm,summarize}.py
      agent/prompts/{prompts.py,prompt_template.yaml}
      agent/tools/{legal_search,web_search}.py
      legal_rag/ingestion_policy.py
    infrastructure/
      elasticsearch/{client,index}.py
      postgres/{checkpoint,connection}.py
      providers/{codecraft,freellm_api,freellm_search,groq}.py
      redis/client.py
    db/{base,session}.py
    db/models/user.py
    core/{config,data_config,exceptions,security}.py
  alembic/
  scripts/
  tests/
  .env.example
  requirements.txt
dataset2/                         local datasets and segmentation tools
```

The tracked dataset snapshot under `backend/app/docs/`, local root scrapers, corpora and experimental directories are offline assets. The Python application root is `backend/`.

## Responsibilities and dependency direction

| Layer | Responsibility |
|---|---|
| API | Validate HTTP input through schemas, resolve the graph from the request and translate results to HTTP responses. Root and combined connectivity probes live in `api/system.py`. |
| Authentication | Clerk owns signup, login and sessions. Any signed-in account has user access. `publicMetadata.role` grants admin access only when its value is `admin`. FastAPI diagnostics require admin access. Conversation checkpoint IDs include the Clerk user ID. |
| Application services | `run_chat` and `stream_chat` take a graph, invoke it and manage conversation IDs and events. The caller can supply an in-memory graph. |
| Domain models | The collection enum and frozen ingestion decision have one canonical definition. Their behavior requires no storage or provider client. |
| Schemas | Pydantic validates chat payloads and legal segments, including strict types, extra metadata and source-line bounds. The legal contract accepts text up to 6,000 characters. |
| Repositories | The JSONL reader owns UTF-8 file access, lazy iteration and error translation. Validation errors carry the physical input line and preserve the Pydantic cause. |
| AI engineering | Agent state, prompts, graph, nodes and tools reside together. The legal policy is a pure function of a validated segment. Its French-first classification sends records to collections and retains ordered review reasons. |
| Infrastructure | PostgreSQL pool/checkpoints, connection probes, Elasticsearch client/index definitions, Redis and provider adapters. `freellm_search.py` calls FreeLLMAPI's search gateway, which selects among search engines configured there. The existing Elasticsearch setup command creates an absent index and returns whether it created one. |
| Database persistence | `db/base.py` owns ORM metadata. `db/models/user.py` maps the users table. `db/session.py` constructs the SQLAlchemy engine and session factory on first use. LangGraph manages its own checkpoint tables. |
| Core configuration | Environment-backed settings and shared configuration defaults. Offline data and Elasticsearch settings can be validated independently. Security and exception modules are existing empty files. |
| Operational scripts | Dataset inspection, validation, audits, profiles and Elasticsearch administration. The tolerant inspector skips malformed rows with diagnostics. The validated reader stops at the first invalid row. |
| Automated tests | Backend unittest suites and frontend stream-parser tests. Test clients and fakes own their resources independently of production startup. |

```mermaid
flowchart TD
    Startup[FastAPI lifespan] --> Infra[Infrastructure clients and checkpointer]
    Startup --> Graph[Compiled agent graph]
    API[HTTP routes] --> Service[Chat application service]
    Service -->|injected graph| Graph
    Graph --> State[Agent state and nodes]
    Scripts[Dataset commands] --> Repo[JSONL repository]
    Repo --> Schema[LegalSegment and SourceLineRange]
    Policy[Ingestion policy] --> Schema
    Policy --> Domain[IngestionDecision and RetrievalCollection]
```

The JSONL reader and policy can be called independently. There is currently no ingestion orchestrator joining them to Elasticsearch. Startup creates the Elasticsearch client, opens the checkpoint pool, calls checkpointer setup, builds the graph and releases runtime resources on shutdown. The model client is selected for the request. The sync PostgreSQL health probe uses psycopg2, while checkpoint persistence uses a Psycopg 3 async pool.

## Configuration

- Server settings read `backend/.env` regardless of the current directory. Process environment variables take precedence. Start with `backend/.env.example` and supply the model name, FreeLLM credentials and runtime store settings. The frontend uses its own `BACKEND_URL`.
- Dataset commands read `DatasetSettings`. Set `LEGAL_DATASET_PATH` to override the checkout-relative default `dataset2/segments_fr_clean.jsonl`. The generic inspector takes its input and output explicitly. The profiler writes `full_corpus_profile.json` in its working directory.
- Elasticsearch code uses `ElasticsearchSettings` for `ELASTICSEARCH_URL`, `ELASTICSEARCH_REQUEST_TIMEOUT` and `ELASTICSEARCH_INDEX`. Index creation stays an explicit operational command. The mapping and analyzer definitions are in `infrastructure/elasticsearch/index.py`.
- Checkpoint DSN precedence is `LANGGRAPH_DATABASE_URL`, then `DATABASE_URL`, then the individual `POSTGRES_*` fields. SQLAlchemy uses `DATABASE_URL`. Existing server validation also requires the separate PostgreSQL and Redis fields. Use a disposable database for tests that enter the real lifespan, which runs checkpoint setup.
- The browser's session list is React state. A backend `conversation_id` is namespaced by Clerk user ID before becoming the graph's persisted `thread_id`. The sidebar resets on reload. Durable session listing remains outstanding.
- Clerk development keys live in the ignored frontend environment file. Claim and link the keyless development application before configuring it in the Clerk Dashboard. Use separate production keys for deployment. `AUTH_ORIGIN` must be the fixed HTTPS frontend origin in production.
- Web search reuses `FREELLMAPI_BASE_URL` and `FREELLMAPI_API_KEY`; Serper, Tavily and other engine credentials remain inside FreeLLMAPI. `WEB_SEARCH_TIMEOUT` controls only the backend-to-gateway request timeout.

## Tests and local verification

From `backend/` with the server settings supplied, run:

```sh
RUN_POSTGRES_INTEGRATION=0 LANGSMITH_TRACING=false PYTHONPATH=. venv/bin/python -m pytest -q
venv/bin/python -m unittest discover -s tests -p test_legal_ingestion.py
venv/bin/python -m unittest discover -s tests -p test_elasticsearch.py
venv/bin/python -m scripts.test_legal_reader
```

The first command exercises chat, model mocks, stream events, graph checkpoints and isolated lifespan. The two focused suites also run in an offline checkout without server credentials. The last command validates up to 1,000 real records read-only. Use temporary JSONL for invalid records, language and length boundaries, blank lines and limits. Exercise analyzer definitions and index creation using a fake Elasticsearch client. Run `npm test` from `frontend/` for the SSE parser. Run `npm run test:e2e` with Clerk development keys to validate authenticated chat, the Next.js proxy and live tool cards in Chromium. The setup creates or reuses a dedicated `+clerk_test` user and keeps its storage state ignored. The opt-in cloud integration writes a unique thread and reads it through a new connection pool.

## Extending the legal pipeline

**The next implementation belongs in `backend/app/ai_engineering/legal_rag/normalization.py`.** That file is reserved in this guide only. When implementing it, take a validated segment as input, specify what the output preserves, and cover the transformation with synthetic French and Arabic examples under `backend/tests/`. Keep provenance available for later stages.

Future retrieval algorithms, evaluation and reranking belong under AI engineering. A concrete index or vector-store client belongs in infrastructure. Give search data access a repository boundary when a real caller exists. A service can coordinate stages when a use case requires ordering them. Add an HTTP route or graph tool only when the capability is ready to expose. External web research uses an explicit FreeLLMAPI provider adapter and a separately tested tool. The graph currently exposes `search_legal_documents` and `web_search`.

## Legal RAG roadmap modules

All stages run offline from `backend/` with `PYTHONPATH=.`. Outputs that are derived from the dataset go under `dataset2/derived/`. Nothing writes to the live index unless a command says so explicitly.

| Phase | Code | Command |
|---|---|---|
| I Data quality, structure, dedup, releases | `ai_engineering/legal_rag/corpus/`, `infrastructure/elasticsearch/aliases.py` | `scripts/audit_corpus.py`, `scripts/corpus_release.py build/diff/apply/index` |
| II Benchmark, splits, statistics | `ai_engineering/legal_rag/evaluation/{benchmark,statistics}.py` | `scripts/benchmark_tools.py known-items/split/annotate/remap/compare --fail-on-regression` |
| III Lexical retrieval | `legal_rag/lexical.py`, `LexicalLegalRetriever` | `scripts/evaluate_retrieval.py --variant lexical`, `scripts/lexical_experiments.py ablation/tune-bm25` |
| IV Dense retrieval | `legal_rag/dense.py`, `infrastructure/embeddings.py` | `scripts/dense_tools.py add-mapping/embed/benchmark/export-pairs/train` (needs `requirements-ml.txt`; a CUDA build of torch for the full corpus) |
| V Hybrid and reranking | `legal_rag/fusion.py`, `infrastructure/rerankers.py`, `HybridLegalRetriever`, `RerankingRetriever` | `scripts/dense_tools.py benchmark-rerankers` |
| VI Query intelligence | `legal_rag/query_intelligence.py`, `PlannedRetriever` | — |
| VII Agentic research | `ai_engineering/agent/research.py`, `legal_rag/evidence.py` | — |
| VIII Legal graph | `legal_rag/legal_graph.py`, `infrastructure/postgres/legal_graph.py` | `scripts/build_legal_graph.py [--load]` |
| IX Context engineering | `legal_rag/context.py` (prompt versions in `PROMPTS`) | — |
| X End-to-end evaluation | `legal_rag/evaluation/end_to_end.py` | `scripts/evaluate_end_to_end.py seed/run [--no-llm] [--robustness]` |
| XI Production | `legal_rag/resilience.py`, `infrastructure/redis/rate_limit.py`, `GET /api/v1/health/retrieval`, `.github/workflows/ci.yml` | `scripts/load_test.py` |
| XII Self-improvement | `legal_rag/improvement.py`, `legal_rag/web_law.py`, `repositories/improvement.py`, `infrastructure/postgres/signals.py` | `scripts/improvement_loop.py collect/missing-laws/gaps/discover/review/publish/stage/queue` |

### Hybrid search

`LEGAL_RETRIEVER=hybrid` adds dense search and reciprocal rank fusion to the lexical retriever.

```mermaid
flowchart LR
    Q[Question] --> R{Cites a law or article?}
    R -->|yes| L[Lexical search, unchanged]
    R -->|no| B[Lexical search, all texts]
    R -->|no| D[Dense search, laws only]
    B --> F[RRF 0.3 / 0.7, dedup, two passages per act]
    D --> F
    D -.->|models down| L
```

- Vectors are in their own index (`tunisian_legal_vectors` alias): 44,539 passages of laws, decree-laws and organic laws, BGE-M3, 1,024 dimensions. The text index is never written. Decrees and orders are reached by lexical search only.
- The models run on the host: `cd backend && PYTHONPATH=. venv/bin/python -m scripts.serve_models` (port 8011, about 1.3 GB of GPU memory, needs `requirements-ml.txt`). When they are down, search falls back to lexical and logs `dense search skipped`.
- After a corpus release, build and alias a new version: `scripts/dense_tools.py build-index --index tunisian_legal --out tunisian_legal_vectors_v2 --model bge-m3 --device cuda`. It resumes, and only embeds changed texts. `EMBEDDING_CACHE_DIR` moves the vector cache.
- Rollback: `LEGAL_RETRIEVER=lexical`, then recreate the backend container.

Measured on 2026-12-26 with `scripts/evaluate_hybrid.py`, on 40 questions written before any dense run, each in French and Arabic. A hit is the governing law in the top five.

| Configuration | French | Arabic | Exact references (138) | Median, French |
|---|---:|---:|---:|---:|
| Lexical | 15% | 0% | 98.6% | 27 ms |
| Dense | 72.5% | 60% | not used | 22 ms |
| **Hybrid (live)** | **77.5%** | **65%** | **98.6%** | **42 ms** |
| Hybrid, BGE reranker | 75% | 65% | 98.6% | 688 ms |
| Hybrid, laws only, BGE reranker | 72.5% | 65% | 21.7% | 688 ms |

`LEGAL_RERANK=true` (with `serve_models --reranker bge-reranker-v2-m3`) stays off: no gain in the top five at 16 times the latency. The questions and labels were drafted by a model, not reviewed by a jurist. They check the law, not the article, and say nothing about whether it is in force. Citation correctness and legal validity were not part of this evaluation.

### Arabic questions

The French index has no Arabic text. For a question in Arabic, `ArabicEditionRetriever` adds the Arabic gazette's laws (`tunisian_legal_ar` alias: 6,739 passages of 1,166 laws, 2006 to 2026).

- The French ranking decides the order. A French passage with an Arabic twin (4,676 pairs: same law, article and gazette issue, similar vectors) is shown in its official Arabic wording and keeps its amendment links. Older laws stay in French.
- Laws whose French text is missing or mostly missing (`fr_missing`, 57 laws, such as 2016-36, 2018-20 and 2018-52) are searched too, with the agent's query and with the user's own question.
- Ranking the whole Arabic edition against the French one, or fusing the question's results with the query's, lowered the top-five score. Neither is used.
- French questions do not use this index. If it is down, the French results are returned. `LEGAL_ARABIC_INDEX=` (empty) turns it off.
- Build: `python3 dataset2/segmentation.py --lang ar --output …/segments.jsonl`, then `cd backend && PYTHONPATH=. venv/bin/python -m scripts.build_arabic_index --segments … --out tunisian_legal_ar_vN --device cuda`, then move the alias.

Measured on 2026-12-27, Arabic questions, governing law in the top five (top ten):

| Questions | Before | With the Arabic edition |
|---|---:|---:|
| 31 new ones, written before the index was searched | 74.2% (74.2%) | 80.6% (87.1%) on the first run, 83.9% (90.3%) after splitting long amending articles |
| 40 earlier test questions | 65% (85%) | 65% (85%) |
| 43 development questions | 81.4% (88.4%) | 79.1% (88.4%) |

The new set was drafted by a model and includes laws known to be missing in French, so it favours this change. Splitting long articles was prompted by a miss in that set: treat 80.6% as the unbiased figure.

The chat graph still exposes the same tools. Its retriever is assembled in the lifespan in this order: `LEGAL_RETRIEVER` (`lexical` by default, `hybrid`, or `bm25` for the original), then the circuit breaker and metrics, then the cache (`LEGAL_SEARCH_CACHE_SECONDS`, 0 turns it off), and finally evidence grading when `LEGAL_RESEARCH_GRADING=true`. `CHAT_RATE_LIMIT_PER_MINUTE` (0 turns it off) limits each Clerk user. It uses Redis when Redis is reachable and an in-process window otherwise. The research graph (`build_research_graph`) is a separate, tested LangGraph: it routes, retrieves, grades, rewrites, answers, verifies and abstains. It is not yet wired to an HTTP route.

The improvement loop never indexes anything by itself. Gaps become candidates only from `OFFICIAL_DOMAINS`. A person approves each candidate before it is staged. Staged pages carry `corpus: "web-official"` and `needs_legal_review`, and reach the index only through a corpus release that passes the regression gate.

Missing statutes take a shorter path. The chat stream stores a signal in `chat_gap_signals` (question text, no user id) when a statute the user named is not in the index; `collect --chat` turns signals into gaps, and `missing-laws` adds the statutes that only Arabic issues print. `discover` downloads official copies and keeps one only if `web_law.check_law` accepts it: French, the expected number, articles in sequence. After `review`, `publish --index NAME` writes its articles straight into that index. It is safe to repeat and must be repeated after each new index. To undo it, delete by `corpus: "web-official"`. The checks do not establish that a law is in force.

### Agent features

All of these use the existing SSE frames. Steps the graph runs itself (`plan_research`, `verify_citations`) are sent as `tool_start`/`tool_result` pairs and saved in the message's `response_metadata`, so a reloaded conversation shows them again.

| Feature | Code | Notes |
|---|---|---|
| Citation check | `agent/nodes/verify.py` | Runs after every cited answer. A second model call compares each claim with its passages. It flags claims and never rewrites the streamed answer. It gives up after 25 s, and the interface then says that the check was unavailable. |
| Article history | `agent/tools/article_history.py` | Tool `trace_article_history`. Uses `provision_links` (commerce, travail, sociétés commerciales) and title/text matching for other codes. Results are unreviewed. |
| Research mode | `agent/nodes/plan.py` | `mode: "research"` on the chat request. Three to five searches run in parallel, then a memo. |
| Document review | `services/documents.py`, `POST /v1/documents` | PDF, DOCX or text, 5 MB, 60 pages, first 30,000 characters, no OCR. The file is not stored. Its text is sent to the model providers and kept in the conversation's checkpoint (`document`) until the conversation is deleted. |
| Letters | `agent/tools/letter.py` | Tool `prepare_letter`. Editing, approval and download happen in the browser. Nothing is sent. |

### Onboarding

`/{lang}/chat` sends a signed-in user without `publicMetadata.profile` to `/{lang}/onboarding`. The page's server action saves the answers through `PUT /v1/profile` in the Postgres table `user_profiles` (keyed by Clerk user ID), then copies `profile` to Clerk public metadata. Postgres is the record. The Clerk copy marks onboarding as done and fills the admin user list. The answers do not reach the agent.

Checkpoint state gained two optional keys, `mode` and `document`.

### Admin area

`/[lang]/admin` is for accounts whose Clerk `publicMetadata` is `{"role": "admin"}`. Set it in the Clerk dashboard (Users → the account → Metadata → Public). Each page calls `requireAdmin` from `frontend/lib/admin.ts`, and every `/v1/admin/*` route depends on the backend `require_admin`. The area is read-only.

| Page | Source |
| --- | --- |
| Overview | `chat_conversations`, `chat_feedback`, `chat_gap_signals`, `chat_turns`; tool calls from Loki |
| Logs, request detail | Loki, last 24 hours. The backend builds the queries from a fixed list of views and a validated UUID |
| Feedback, gaps | PostgreSQL, with CSV export through `/api/admin/export` |
| Users | Clerk accounts and conversation counts |
| System | Live checks of Elasticsearch, PostgreSQL, Redis, the model catalog and Prometheus |

`services/turns.py` watches the chat stream and saves one `chat_turns` row per answer: outcome, mode, timings, and tool and claim counts. The row holds no text, user or conversation id. Rows start when this version is first deployed.

`LOKI_URL` and `PROMETHEUS_URL` point to the monitoring stack. When it is stopped, the log pages say so and the other pages keep working.

### PDF library

`/bibliotheque` searches the official PDFs on the external disk: JORT issues (`jort-pdfs/`, with their Markdown text), the statutes printed in them, and the circulars and notes of `tunisian_legal_corpus/`. The index is one SQLite FTS5 file, `dataset2/derived/library/library.sqlite`. Pages and PDFs are public, like the publications themselves; the service is read-only and returns only files the index names.

It runs on the host, not in Compose, because Docker Desktop cannot mount the external disk. The frontend reaches it through `LIBRARY_URL`.

```sh
# from backend/, with PYTHONPATH=.
venv/bin/python -m scripts.build_library --segments ../dataset2/segments_fr_clean.v10.jsonl  # after each corpus version
venv/bin/python -m scripts.serve_library                                                     # port 8010, keep running
```

### Rebuilding the French dataset

`dataset2/*.py` is versioned; the data beside it is not. Never edit a published JSONL in place: build the next version, check it, then switch.

```sh
# from dataset2/
python3 test_segmentation.py && python3 test_make_fr_clean.py
python3 segmentation.py --lang fr --output segments_fr.v7.jsonl
python3 make_fr_clean.py segments_fr.v7.jsonl segments_fr_clean.v7.jsonl

# from backend/, with PYTHONPATH=. and Elasticsearch running
venv/bin/python scripts/corpus_release.py --dataset ../dataset2/segments_fr_clean.v7.jsonl build v7
ELASTICSEARCH_INDEX=tunisian_legal venv/bin/python scripts/corpus_release.py index create 7
ELASTICSEARCH_INDEX=tunisian_legal_v7 venv/bin/python -m scripts.index_legal_corpus --dataset ../dataset2/segments_fr_clean.v7.jsonl
ELASTICSEARCH_INDEX=tunisian_legal venv/bin/python scripts/corpus_release.py index promote 7
```

The application then reads `ELASTICSEARCH_INDEX=tunisian_legal`, an alias, so later versions switch and roll back without a configuration change. `tunisian_legal_chunks_v1` is a concrete index and cannot also be an alias.

- `text` holds source text only. Titles and article labels are separate fields; `embedding_text` joins them when embedding.
- An annex (`is_annex`) shares its approving act's `parent_id`, and its title starts with "Annexe —". An article whose act is unknown has no title and carries `uncertain_parent`.
- A code, convention or constitution printed without its adopting act takes its own heading as title and carries `title_from_heading`; it has no `instrument_number`. A second code printed after the first starts its own text when the article numbering restarts.
- `backend/scripts/grading_sheet.py` turns a questions file into a spreadsheet for a lawyer to grade and imports the grades as qrels.
- `legal_rag/code_names.py` resolves "article N of code X" (or the Constitution) for search and `lookup_legal_reference`. It returns the article as first published plus laws that restate it as "(nouveau)"; it does not know about repeals. Add a line to `CODES` for a new code.
- `dataset2/pist_recover.py` fetches French gazettes missing from `journal-officiel/` from pist.tn and accepts one only when its masthead matches. `merge` puts re-split issues into a new dataset version.
- `dataset2/pist_correct.py` compares the laws with the pist.tn catalogue: `restore` puts back headings the scan lost and removes invented articles (in copies, never in `journal-officiel/`), `plan`/`apply` correct misread law numbers. The catalogue has mistakes too: check each proposal against the printed gazette and list the refuted ones in `CATALOGUE_ERRORS`.
- `scripts/build_code_status.py` lists every change to the Code de commerce, Code du travail and Code des sociétés commerciales (`legal_rag/code_status.py`) for a jurist to check. It writes `dataset2/code_status/` and does not affect search. `legal_graph.py` follows laws cited by number; this follows codes cited by name.
- A release stores a text hash and a whole-record hash per chunk. `diff` and `apply` use the second, so a corrected title is re-indexed and a record that stops being legal is deleted. Moving judgments between releases uses the first.

## Decisions and extraction strategy

- Keep ordinary calls in process while these modules share a deployment. The separate frontend already has a versioned HTTP boundary. Additional internal services would introduce transport failures and versioning work before there is independent load.
- Offline ingestion is the first extraction candidate. A future process can reuse the segment contract, lazy reader and policy while owning scheduling and writes. Version its input and output contracts when there are independent producers and consumers.
- Retrieval can later expose a query/result contract once the new implementation exists. Extract embeddings separately only if model hardware, batch throughput or scaling justifies it. External research can follow provider limits and latency independently.
- Keep conversation orchestration and graph persistence together while they share thread state and checkpoint lifecycle. Before exposing conversations across users, establish authentication and ownership at the API boundary.
- The existing SSE encoding remains in the chat service to preserve its Python streaming interface. Several provider-error translations still use Groq-specific exception classes. Chat through the OpenAI-compatible provider retains its existing generic fallback. Alembic autogeneration still needs model metadata and a revision strategy. None of those changes is needed to continue the manual ingestion work.

## Migration inventory

Paths in the table are relative to `backend/app/`. “Export” means the old module still imports and exposes the canonical Python objects, including exception identity.

| Previous file | Canonical file or disposition |
|---|---|
| `config.py` | `core/config.py` and new `core/data_config.py`. Export retained. |
| `schemas/index.py` | `schemas/legal_segment.py`. Export retained. |
| `models/RetrievalModel.py` | `models/ingestion.py`, moved from the edited working copy including its local imports. |
| `schemas/policy.py` | `ai_engineering/legal_rag/ingestion_policy.py`. Export retained. Removed duplicate domain types and fixed the broken segment import. |
| `ai_engineering/legal_rag/reader.py` | `repositories/legal_segments.py`. Export retained. |
| `ai_engineering/legal_rag/index.py` | `infrastructure/elasticsearch/index.py`. Export retained. |
| `services/Elasticsearch/connection.py` | `infrastructure/elasticsearch/client.py`. Retired the old package export in `services/Elasticsearch/__init__.py`. |
| `services/PostgreSQL/connection.py`, `services/Redis/connection.py` | `infrastructure/postgres/connection.py`, `infrastructure/redis/client.py`. |
| `services/codecraft/connection.py`, `services/groq/connection.py`, `services/freellm_api.py` | `infrastructure/providers/codecraft.py`, `groq.py`, `freellm_api.py`. Removed the two old empty package initializers. |
| `schemas/agent.py`, `ai_engineering/agent/deps.py` | `ai_engineering/agent/state.py`, `api/dependencies.py`. State export retained. |
| `ai_engineering/agent/checkpoint.py` | `infrastructure/postgres/checkpoint.py`. Export and initializer command retained. |
| `ai_engineering/agent/tools/OpenaiTools.py` | Removed. Tool dependencies are injected, and legal search lives in `ai_engineering/agent/tools/legal_search.py`. |
| `db/models/User.py`, `db/base.py` | `db/models/user.py` imports the canonical `Base`. Session construction moved into `db/session.py`; `db.base` still supports its existing session and engine imports. |
| `main.py` | Runtime composition stays here. Root HTTP handlers moved to new `api/system.py`. |
| `ai_engineering/rag/ingest.py`, `ai_engineering/rag/search.py` | Removed the old PDF chunker/indexer, BGE-M3 encoder and PostgreSQL hybrid search. Removed `backend/tests/test_rag_ingest.py` and the graph's legal-search registration. |

Other modified files in the migration:

- Agent and routes: `graph.py`, `init_checkpoints.py`, `nodes/llm.py`, `nodes/summarize.py`, `prompts/prompt_template.yaml`, `api/v1/chatbot.py`, `api/v1/health.py`.
- Commands under `backend/scripts/`: `audit_legal_dataset.py`, `audit_metadata_by_kind.py`, `check_elasticsearch.py`, `init_legal_index.py`, `profile_corpus.py`, `test_analyzers.py`, `test_legal_reader.py`, `test_legal_schema.py`.
- Under `backend/tests/`, updated `test_chat.py`, `test_config.py`, `test_groq.py`, `test_lifespan.py`, `test_postgres_checkpoint.py`, `test_postgres_checkpoint_integration.py`, `test_redis.py`, `test_streaming.py` and `test_summarize.py`. Added `test_legal_ingestion.py` and `test_elasticsearch.py`.
- Updated root `.gitignore`, `backend/.env.example` and `backend/requirements.txt`. Added this guide and root `AGENTS.md`. The dependency removals are `torch` and `sentence-transformers`, used by the retired retriever. PyMuPDF remains for the bundled PDF extractors. PostgreSQL, Redis, Elasticsearch, ORM, graph and provider dependencies support surviving code. No dependency was added.

### Refactor verification

| Check | Result |
|---|---|
| Backend before migration, with live resources disabled | 36 discovered. 18 passed, 16 errors, one failure, one skipped. Stale chat mocks, missing settings in a test fixture and Groq health tests entering the PostgreSQL lifespan accounted for these results. |
| Backend after migration, with an external-connection guard | 49 discovered. 48 passed, one opt-in PostgreSQL persistence test skipped. Isolated lifespan, checkpoint cleanup, conversation isolation, SSE and the clock-tool round trip were exercised. |
| HTTP and Elasticsearch definitions | Canonically serialized OpenAPI and the full mappings/settings matched their pre-migration SHA-256 fingerprints. The frontend stream test command passed before and after. |
| Legal pipeline | AST comparisons matched for both schemas, both domain types, the reader, exception, script detector and policy functions. The reader validated 1,000 real segments. The schema check, reader report, both audits, generic inspector and profiler also ran against temporary input with no server credentials. |
| Imports and persistence | All 54 application and script modules imported with connection and engine construction guarded. Static internal imports admitted a topological ordering. The ORM user model and lazy session factory passed an in-memory SQLite write/read check. |
| Live services | No live index creation, migration or database write was part of verification. Provider availability, Elasticsearch tokenization on a live server and PostgreSQL checkpoint durability against a deployed database remain unverified. |
