# Meeting Intelligence

Ask questions about meeting transcripts and get answers that link back to the moment they were said.

Upload transcripts with speaker labels and timestamps. The app indexes them for search, extracts a summary, decisions and action items, and answers questions in a chat. Every claim in an answer carries a numbered source; clicking it opens the transcript at that timestamp.

> **Draft status.** Sections marked ✍️ contain the facts of what was built and why, as notes. They need to be rewritten in my own words before submission. Screenshots are still to be added.

## Quick start

Requirements: Docker, and an Anthropic API key for answers and insight extraction.

```bash
cp .env.example .env        # then set OPENAI_API_KEY or ANTHROPIC_API_KEY
docker compose up -d --build
```

Open http://localhost:3000 and click **Load 3 sample meetings**.

Without a key the app still starts: uploads are indexed and searchable, and a question returns the best-matching passages instead of a written answer.

If ports 3000 or 8000 are taken, set `FRONTEND_PORT` and `BACKEND_PORT` in `.env`.

### Development

```bash
docker compose up -d db                 # Postgres with pgvector on :5433
cd backend && uv sync && OPENAI_API_KEY=... uv run uvicorn app.main:app --reload   # :8000
cd frontend && npm install && npm run dev                                             # :3000

make test             # 42 backend tests (unit + integration), 6 front end tests
make lint
make eval-retrieval   # no API key needed
make eval-answers     # needs a model key; about 60 model calls per run
```

`uv run python -m tests.fake_server` runs the real backend with a stand-in model, for UI work without a key.

### Transcript format

```
Title: Architecture Review
Date: 2026-10-20
Participants: Priya Nair, Marcus Reid

[00:00:05] Priya Nair: This is the internal architecture review.
[00:00:19] Marcus Reid: The prototype went over well.
```

Header lines are optional. `00:00:05 Name: text` and `Name (00:00:05): text` are also accepted.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js UI<br/>library · chat · source panel]
  end
  subgraph Backend[FastAPI]
    API[Routes]
    ING[Ingest<br/>parse → chunk → embed]
    EXT[Insight extraction]
    CHAT[Chat loop<br/>bounded tool use]
    RET[Hybrid retriever<br/>vector + keyword → RRF]
  end
  PG[(Postgres + pgvector<br/>meetings · chunks · insights · traces)]
  EMB[bge-small<br/>local ONNX]
  LLM[OpenAI or Claude API]

  UI -- upload --> API --> ING --> PG
  ING --> EMB
  ING -. after response .-> EXT --> LLM
  EXT --> PG
  UI -- question, SSE --> API --> CHAT
  CHAT <--> LLM
  CHAT -- tools --> RET --> PG
  RET --> EMB
  CHAT -- trace --> PG
```

**Ingest.** A transcript is parsed into utterances, grouped into chunks of whole speaker turns, embedded locally and stored in one transaction. The upload returns as soon as the meeting is searchable. Insight extraction (summary, decisions, action items, each with the timestamp where it was agreed) runs afterwards as one structured-output model call; if it fails, the meeting stays searchable and the UI says so.

**Chat.** The model gets four tools: `search_transcripts`, `list_action_items`, `list_decisions`, `list_meetings`. It decides which to call, the backend runs them, and the loop continues for at most five iterations. The answer streams to the browser over server-sent events. After the last token the backend checks every citation marker against the passages retrieved in that turn and drops any that were not.

**Code layout.**

```
backend/app
  domain.py          plain dataclasses, no framework imports
  ingest/            parser, chunker, extraction schema, ingest service
  retrieval/         embedder port, rank fusion, hybrid retriever
  chat/              prompt, tools, citation checks, chat loop
  llm/               model ports (base.py) with OpenAI and Claude adapters
  db.py + schema.sql all SQL
  container.py       the one place that wires concrete classes together
  api/               thin HTTP routes
backend/tests        unit tests with fakes, integration tests on real Postgres
backend/evals        golden questions, retrieval eval, answer eval
frontend             Next.js app: components/ and lib/
```

Services depend on small `Protocol` interfaces, so tests swap in a scripted model and a hashing embedder without patching.

## RAG and LLM approach ✍️

> Notes of what was done and the alternatives. Rewrite in my own words.

### Why not plain RAG

- Meeting questions come in two shapes. "What did Tom say about de-identification?" is a retrieval question. "List all action items" is not: top-k retrieval returns the best few passages and silently misses the rest.
- So aggregate facts are extracted once at ingest into a table, and the chat model picks between searching and listing.
- Alternative considered: always retrieve then generate (one call, cheaper, faster). Rejected because it gets the list questions wrong.
- Alternative considered: a classifier that routes the question. The tool loop does the same job and also allows a second search with different wording.
- Cost of this choice: at least two model calls per answer, so more latency and tokens.

### Chunking

- Chunks are runs of whole speaker turns, about 180 words, with one turn of overlap. A turn is never cut unless it alone exceeds a chunk, then it is split on sentences.
- Each chunk keeps `[mm:ss] Speaker:` on every line, so the speaker and time are inside the text that is embedded and shown to the model.
- The meeting title is prefixed to the text that is embedded (not to the stored text), so a chunk carries its meeting context.
- Alternatives: fixed token windows (cut mid-sentence, lose the speaker), one chunk per utterance (too little context: "Agreed." is useless alone), topic segmentation with a model (more cost at ingest, not needed at this size).
- Known gap: the 180-word target was chosen by reading chunks, not tuned on the eval.

### Retrieval

- Hybrid: pgvector cosine search plus Postgres full-text search, 20 candidates each, merged with reciprocal rank fusion, top 6 returned.
- Why hybrid: transcripts are full of names, dates and product terms where exact match matters; embeddings handle paraphrase.
- Keyword detail: `plainto_tsquery` ANDs all terms and returns nothing for a full question, so the query is rewritten to OR.
- Measured on the 19 answerable golden questions (see Quality):

  | mode | hit@1 | hit@3 | hit@6 | MRR |
  |---|---|---|---|---|
  | vector | 0.53 | 0.95 | 1.00 | 0.72 |
  | keyword | 0.89 | 0.95 | 1.00 | 0.93 |
  | hybrid | 0.89 | 1.00 | 1.00 | 0.95 |

- Not done: a reranker, query rewriting from chat history, metadata filters by date.

### Models

- **LLM:** two adapters behind one interface, chosen by which key is set (`LLM_PROVIDER` forces one). Models are set by `CHAT_MODEL` / `EXTRACTION_MODEL`.
  - **OpenAI (what this was run and checked with):** `gpt-5.4-mini` by default, picked for cost. Chat uses Chat Completions with strict function tools and no reasoning, because that endpoint rejects tools combined with reasoning on this model; extraction uses structured outputs at `medium` reasoning.
  - **Anthropic:** `claude-opus-5-5` by default, with a server-side fallback on refusals. Written against the SDK and covered by the same unit tests through fakes, but never run against the live API.
  - No model comparison has been run on the answer eval; that is the first quality/cost experiment to do.
- **Embeddings:** `BAAI/bge-small-en-v1.5` (384 dimensions) run locally through fastembed. No second API key, no per-token cost, transcript text is not sent to an embedding provider. Trade-off: English only, and lower quality than large hosted models.
- **Vector store:** pgvector in the same Postgres as the rest of the data. One system to run, filters and joins in SQL, transactional ingest. A dedicated vector database would only pay off at a scale this does not have.
- **Orchestration:** no framework. The tool loop is about 100 lines in `chat/service.py` on the Anthropic SDK. LangGraph and similar were considered; for one loop with four tools they add concepts without removing code.

### Prompt and context management

- The system prompt explains who is asking and why a wrong answer is costly, describes when each tool fits, and sets the grounding and citation rules. It is in `chat/prompts.py`.
- Earlier turns are sent as plain text only, capped at the last 8 messages. Tool results from earlier turns are dropped, so context does not grow with every search.
- Each search returns at most 6 chunks.
- When a meeting is selected in the UI, the backend forces that meeting id on every tool call. The scope is enforced in code, not left to the prompt.
- Prompt caching is not used: the prompt plus tools is below the minimum cacheable size.

### Guardrails

- **Grounding:** answers must cite tool results; citations the model did not retrieve are removed and logged; an answer with no citations is flagged in the UI.
- **Prompt injection:** the prompt states that transcript text is recorded speech, not instructions. The sample data includes a participant quoting an injection attempt, and the golden set has a question about it.
- **Input limits:** 2 MB uploads, UTF-8 text only, 2,000-character questions, 40 history messages.
- **Loop bound:** five iterations; on the last one tools are disabled so the model must answer.
- **Failure handling:** model errors map to messages safe to show; refusals and truncation are reported, not rendered as answers; extraction failure never blocks search.
- **Output:** model text is rendered as React nodes by a small parser, never as HTML.
- Not done: authentication, per-user rate limits, PII redaction.

### Quality

- `evals/golden.jsonl`: 20 questions over the sample meetings with the expected answer and the timestamp where it is said. Types: fact, decision, action item, speaker, cross-meeting, one unanswerable, one about an injection attempt.
- `evals/retrieval_eval.py`: is the right passage in the top k, per mode. No model needed. Runs in CI and fails the build below 0.9 hit@6.
- `evals/answer_eval.py`: asks each question through the real API, checks that a citation covers the expected moment, and has a judge model compare the answer to the expected one. **Run on the first 5 of 20 questions only** (`--limit 5`, `gpt-5.4-mini` answering and judging): 5/5 correct, 5/5 citing the expected moment, median 2.7 s. Those five are single-fact lookups; the cross-meeting, speaker and unanswerable questions have not been run. A full run is about 60 model calls.
- Caveat: I wrote both the transcripts and the questions, and the corpus is 19 chunks. The retrieval numbers are optimistic and the strong keyword score partly reflects shared wording. They are a regression check, not a benchmark.

### Observability

- JSON logs (structlog) with a request id on every line.
- Every chat turn is stored in `chat_traces`: question, answer, tool calls, retrieved and cited chunk ids, rejected citations, tokens, latency, stop reason, and the user's thumbs up or down.
- The UI shows latency, lookups and tokens under each answer, expandable to the tool calls.
- Not done: metrics endpoint, distributed tracing, dashboards.

## Productionizing on AWS ✍️

> Outline. Rewrite in my own words.

- **Compute:** both containers on ECS Fargate behind an ALB. The API is stateless, so it scales horizontally.
- **Data:** RDS or Aurora PostgreSQL with pgvector. Versioned migrations (Alembic) replace the startup schema file.
- **Ingest:** move extraction and embedding off the request path to SQS plus a worker, with retries and a dead-letter queue. Raw transcripts go to S3.
- **Model access:** Claude through Amazon Bedrock, so data stays inside the AWS account and agreements already in place. For healthcare clients this decides whether the system can be used at all.
- **Security:** OIDC login, a tenant id on every row with row-level security, secrets in Secrets Manager, TLS everywhere, encryption at rest, private subnets.
- **Scale:** the HNSW index is already in place. Past a few million chunks, look at partitioning by tenant or a dedicated vector store. Add a reranker when the corpus grows enough that top-6 precision drops.
- **Cost and latency:** run the answer eval against a cheaper model; cache embeddings of repeated queries; batch extraction.
- **Operations:** OpenTelemetry traces, alarms on error rate and latency, the answer eval as a deploy gate, a weekly review of thumbs-down traces.

## Engineering standards ✍️

Followed:

- Ports and adapters: services depend on interfaces; one composition root.
- Tests at two levels: 34 unit tests with fakes, 8 integration tests through HTTP on real Postgres.
- 12-factor configuration from environment variables; no secrets in the repository.
- Containers with health checks, a non-root user, and the embedding model baked into the image.
- CI: lint, format check, type check, tests, production build, retrieval eval.

Skipped, knowingly:

- Schema migrations (one idempotent SQL file).
- Authentication and multi-tenancy.
- Front end component and end-to-end tests (only pure functions are tested).
- Background jobs run in-process and are lost if the server restarts mid-extraction.
- Conversations are held in the browser and not persisted.

## How I used AI tools ✍️

> To write myself: which tools, how the work was split, what I reviewed and changed, my do's and don'ts.

## What I would do with more time ✍️

- Run and iterate on the answer eval; compare a cheaper model.
- Voice-to-transcript upload.
- Real transcripts (for example the AMI corpus) instead of ones I wrote.
- Reranking and follow-up question rewriting.
- Persisted conversations, auth, and a traces page in the UI.

## Screenshots

_To add._
