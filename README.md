# Meeting Intelligence

Ask questions about meeting transcripts and get answers that link back to the moment they were said.

You upload transcripts with speaker labels and timestamps. The app indexes them for search, pulls out a summary, the decisions and the action items, and answers questions in a chat. Every claim in an answer carries a numbered source, and clicking it opens the transcript at that timestamp.

![An answer with numbered sources, and the transcript opened at the cited moment](docs/screenshots/answer-with-source.jpg)

![Decisions and action items extracted from a meeting](docs/screenshots/insights.jpg)

## Quick start

You need Docker and an OpenAI or Anthropic API key.

```bash
cp .env.example .env        # then set OPENAI_API_KEY or ANTHROPIC_API_KEY
docker compose up -d --build
```

Open http://localhost:3000 and click **Load 3 sample meetings**.

The app also starts without a key. Uploads are still indexed and searchable, and a question returns the best-matching passages instead of a written answer.

If ports 3000 or 8000 are taken, set `FRONTEND_PORT` and `BACKEND_PORT` in `.env`.

### Development

```bash
docker compose up -d db                 # Postgres with pgvector on :5433
cd backend && uv sync && OPENAI_API_KEY=... uv run uvicorn app.main:app --reload   # :8000
cd frontend && npm install && npm run dev                                             # :3000

make test             # 48 backend tests (unit + integration), 35 front end tests
make lint
make eval-retrieval   # no API key needed
make eval-answers     # needs a model key; about 60 model calls per run
```

`uv run python -m tests.fake_server` runs the real backend with a stand-in model, which is handy for UI work without spending tokens.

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

**Ingest.** A transcript is parsed into utterances, grouped into chunks of whole speaker turns, embedded locally and stored in one transaction. The upload returns as soon as the meeting is searchable. Insight extraction (summary, decisions, action items, each with the timestamp where it was agreed) runs afterwards as one structured-output model call. If it fails, the meeting stays searchable and the UI says so.

**Chat.** The model gets four tools: `search_transcripts`, `list_action_items`, `list_decisions` and `list_meetings`. It decides which to call, the backend runs them, and the loop continues for at most five iterations. The answer streams to the browser over server-sent events. After the last token the backend checks every citation marker against the passages retrieved in that turn and drops any that were not.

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
frontend             Next.js app: components/ (screens), components/ui/ (shared pieces), lib/
```

Services depend on small `Protocol` interfaces, so tests swap in a scripted model and a hashing embedder without patching anything.

## RAG and LLM approach

### Why not plain RAG

Questions about meetings come in two shapes. "What did Tom say about de-identification?" is a retrieval question. "List all the action items" is not, because top-k retrieval hands back the best few passages and quietly misses the rest. So I extract the aggregate facts once, at ingest, into a table, and let the chat model choose between searching and listing.

The simpler option was to always retrieve and then generate. It is one model call, so cheaper and faster, but it gets list questions wrong, and those are exactly what people ask after a meeting. I also thought about a classifier that routes each question. The tool loop does the same job and has one more advantage: the model can search a second time with different wording when the first search comes back thin.

The price is at least two model calls per answer, which costs latency and tokens.

### Chunking

Chunks are runs of whole speaker turns, about 180 words, with one turn of overlap. A turn is never cut unless it is longer than a chunk on its own, in which case it is split on sentence boundaries. Every line keeps its `[mm:ss] Speaker:` prefix, so the speaker and time are part of the text that gets embedded and shown to the model. The meeting title is added to the embedded text only, so a chunk carries its meeting context without cluttering what the user reads.

Fixed token windows would cut sentences in half and lose the speaker. One chunk per utterance gives too little context ("Agreed." is useless alone). Topic segmentation with a model adds ingest cost that this corpus does not justify.

The 180-word target came from reading the chunks, not from tuning against the eval. That is a gap.

### Retrieval

Retrieval is hybrid: pgvector cosine search and Postgres full-text search, 20 candidates each, merged with reciprocal rank fusion, top 6 returned. Transcripts are full of names, dates and product terms where an exact match matters, and embeddings cover paraphrase.

One detail worth knowing: `plainto_tsquery` ANDs every term, so a full-sentence question returns nothing. I rewrite the query to OR.

Measured on the 19 answerable golden questions:

| mode | hit@1 | hit@3 | hit@6 | MRR |
|---|---|---|---|---|
| vector | 0.53 | 0.95 | 1.00 | 0.72 |
| keyword | 0.89 | 0.95 | 1.00 | 0.93 |
| hybrid | 0.89 | 1.00 | 1.00 | 0.95 |

There is no reranker, no query rewriting from chat history and no date filter yet.

### Models

**LLM.** There are two adapters behind one interface, and the app picks one from whichever key is set (`LLM_PROVIDER` forces a choice). Models are set with `CHAT_MODEL` and `EXTRACTION_MODEL`.

- OpenAI is what I ran and checked this with. The default is `gpt-5.4-mini`, chosen for cost. Chat uses Chat Completions with strict function tools and reasoning turned off, because that endpoint rejects tools combined with reasoning on this model. Extraction uses structured outputs at medium reasoning.
- Anthropic defaults to `claude-opus-5-5`, with a server-side fallback when a request is refused. This adapter is covered by the same unit tests through fakes, but I have not run it against the live API.

I have not compared models on the answer eval. That is the first quality-versus-cost experiment I would run.

**Embeddings.** `BAAI/bge-small-en-v1.5` (384 dimensions), run locally through fastembed. There is no second API key and no per-token cost, and transcript text never goes to an embedding provider. The trade-off is that it is English only and weaker than the large hosted models.

**Vector store.** pgvector, in the same Postgres as everything else. One system to run, filters and joins in plain SQL, and ingest is transactional. A dedicated vector database only pays off at a scale this app does not have.

**Orchestration.** No framework. The tool loop is about 100 lines in `chat/service.py`. I looked at LangGraph and similar libraries; for one loop with four tools they add concepts without removing code.

### Prompt and context management

The system prompt (in `chat/prompts.py`) explains who is asking and why a wrong answer is costly, says when each tool fits, and sets the grounding and citation rules.

Earlier turns are sent as plain text only, capped at the last 8 messages. Tool results from earlier turns are dropped, so the context does not grow with every search. Each search returns at most 6 chunks.

When a meeting is selected in the UI, the backend forces that meeting id onto every tool call. The scope is enforced in code, not left to the prompt.

Prompt caching is not used, because the prompt plus tools is below the minimum cacheable size.

### Guardrails

- **Grounding.** Answers must cite tool results. Citations the model did not retrieve are removed and logged, and an answer with no citations is flagged in the UI.
- **Prompt injection.** The prompt says that transcript text is recorded speech, not instructions. The sample data includes a participant quoting an injection attempt, and the golden set has a question about it.
- **Input limits.** 2 MB uploads, UTF-8 text only, 2,000-character questions, 40 history messages.
- **Loop bound.** Five iterations. On the last one tools are disabled, so the model has to answer with what it has.
- **Failure handling.** Model errors map to messages that are safe to show. Refusals and truncated answers are reported, not rendered as answers. A failed extraction never blocks search.
- **Output.** Model text is rendered as React nodes by a small parser, never as HTML.

There is no authentication, per-user rate limiting or PII redaction.

### Quality

`evals/golden.jsonl` holds 20 questions over the sample meetings, each with the expected answer and the timestamp where it is said. They cover facts, decisions, action items, speaker-specific and cross-meeting questions, one that the transcripts cannot answer, and one about the injection attempt.

`evals/retrieval_eval.py` checks whether the right passage is in the top k for each mode. It needs no model, runs in CI, and fails the build below 0.9 hit@6.

`evals/answer_eval.py` asks each question through the real API, checks that a citation covers the expected moment, and has a judge model compare the answer with the expected one. I have only run it on the first 5 of the 20 questions (`--limit 5`, with `gpt-5.4-mini` both answering and judging) to keep API spend down: 5 of 5 correct, 5 of 5 citing the expected moment, median 2.7 seconds. Those five are single-fact lookups. The cross-meeting, speaker and unanswerable questions have not been run.

A caveat on all of these numbers: I wrote both the transcripts and the questions, and the corpus is 19 chunks. The retrieval scores are optimistic, and the strong keyword result partly reflects shared wording between question and transcript. They work as a regression check, not as a benchmark.

### Observability

Logs are JSON (structlog) with a request id on every line. Every chat turn is stored in a `chat_traces` table: the question, the answer, tool calls, retrieved and cited chunk ids, rejected citations, tokens, latency, stop reason and the user's thumbs up or down. The UI shows latency, lookups and tokens under each answer, and expands to the tool calls.

There is no metrics endpoint, distributed tracing or dashboard.

## Productionizing on AWS

- **Compute.** Both containers on ECS Fargate behind an ALB. The API is stateless, so it scales horizontally.
- **Data.** RDS or Aurora PostgreSQL with pgvector. Versioned migrations (Alembic) would replace the schema file applied at startup.
- **Ingest.** Extraction and embedding move off the request path to SQS and a worker, with retries and a dead-letter queue. Raw transcripts go to S3.
- **Model access.** For a healthcare client the question is where the data goes. Claude through Amazon Bedrock keeps it inside the AWS account and the agreements already in place, and the Anthropic adapter is the starting point for that. Staying on OpenAI would mean a zero-retention agreement or Azure OpenAI.
- **Security.** OIDC login, a tenant id on every row with row-level security, secrets in Secrets Manager, TLS everywhere, encryption at rest, private subnets.
- **Scale.** The HNSW index is already there. Past a few million chunks I would look at partitioning by tenant or a dedicated vector store, and add a reranker once top-6 precision starts to drop.
- **Cost and latency.** Compare models on the answer eval, cache embeddings of repeated queries, batch extraction.
- **Operations.** OpenTelemetry traces, alarms on error rate and latency, the answer eval as a deploy gate, and a weekly review of thumbs-down traces.

## Engineering standards

What I followed:

- Ports and adapters. Services depend on interfaces, and there is one composition root.
- Back end tests at two levels: unit tests with fakes, and integration tests through HTTP on a real Postgres.
- Front end component tests that use the app the way a person does: ask, open a citation, land on the quoted line, close it. They include keyboard, focus and axe accessibility checks.
- Accessibility: keyboard access throughout, managed focus, finished answers announced once to screen readers, and reduced motion respected. I ran axe in a browser at 320, 375, 820 and 1440 px, with no violations. I have not tested with an actual screen reader.
- A responsive layout. The library and the transcript sit beside the chat when there is room and become drawers when there is not.
- 12-factor configuration from environment variables, with no secrets in the repository.
- Containers with health checks, a non-root user, and the embedding model baked into the image.
- CI for lint, format check, type check, tests, production build and the retrieval eval.

What I skipped on purpose:

- Schema migrations. There is one idempotent SQL file.
- Authentication and multi-tenancy.
- Automated end-to-end browser tests. The component tests mock the API.
- A job queue. Background extraction runs in-process and is lost if the server restarts mid-run.
- Persisted conversations. They live in the browser.

## How I used AI tools

I built this with Claude Code as a pair programmer. I set the direction and it wrote most of the code.

I started by having it compare the four assignment options for feasibility, and went with meeting intelligence. During the build I made the calls that changed the shape of the project: running on OpenAI when that was the key I had, which is why there is a second adapter behind the model interface; defaulting to a small model; and keeping paid API calls to a minimum, which is why the answer eval has only been run on five questions.

Nothing was accepted on the strength of "it compiles". Each piece was checked by running it: the test suite, the retrieval eval against the containerised backend, real questions through the chat endpoint, and the UI in a browser. That caught real problems, for example the OpenAI endpoint rejecting tools combined with reasoning, and an ignore rule that would have committed eval output.

What I would tell someone else doing the same:

- Ask for the trade-offs and the rejected alternatives, not only the code. That is where most of this README comes from.
- Make it prove things work with tests and real runs, and have it say plainly what it could not verify.
- Keep API keys out of the chat and out of the repository.
- Do not let it grow the scope. A small system you can explain beats a large one you cannot.

## What I would do with more time

- Run the full answer eval, iterate on the failures and compare models.
- Voice-to-transcript upload.
- Real transcripts (for example the AMI corpus) instead of ones I wrote.
- Reranking and follow-up question rewriting.
- Persisted conversations, authentication and a traces page in the UI.
