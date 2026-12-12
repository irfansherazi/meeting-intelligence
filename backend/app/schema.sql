-- Idempotent schema, applied at startup. A real deployment would use versioned
-- migrations (Alembic); see the README.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS meetings (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title            text NOT NULL,
    meeting_date     date,
    participants     text[] NOT NULL DEFAULT '{}',
    duration_seconds integer NOT NULL DEFAULT 0,
    summary          text,
    topics           text[] NOT NULL DEFAULT '{}',
    -- indexed: searchable. ready: insights extracted. insights_failed / insights_skipped: still searchable.
    status           text NOT NULL DEFAULT 'indexed',
    status_detail    text,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS utterances (
    meeting_id    uuid NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    idx           integer NOT NULL,
    speaker       text NOT NULL,
    start_seconds integer NOT NULL,
    text          text NOT NULL,
    PRIMARY KEY (meeting_id, idx)
);

CREATE TABLE IF NOT EXISTS chunks (
    id            bigserial PRIMARY KEY,
    meeting_id    uuid NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    idx           integer NOT NULL,
    start_seconds integer NOT NULL,
    end_seconds   integer NOT NULL,
    speakers      text[] NOT NULL,
    text          text NOT NULL,
    embedding     vector(384) NOT NULL,
    tsv           tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);
CREATE INDEX IF NOT EXISTS chunks_meeting_idx ON chunks (meeting_id, idx);
CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);

CREATE TABLE IF NOT EXISTS insights (
    id            bigserial PRIMARY KEY,
    meeting_id    uuid NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    kind          text NOT NULL CHECK (kind IN ('decision', 'action_item')),
    text          text NOT NULL,
    owner         text,
    due           text,
    start_seconds integer NOT NULL,
    chunk_id      bigint REFERENCES chunks(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS insights_meeting_idx ON insights (meeting_id, kind);

-- One row per chat turn: what was asked, what was retrieved, what it cost.
CREATE TABLE IF NOT EXISTS chat_traces (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at     timestamptz NOT NULL DEFAULT now(),
    question       text NOT NULL,
    answer         text NOT NULL,
    scope_meeting  uuid,
    model          text NOT NULL,
    tool_calls     jsonb NOT NULL DEFAULT '[]',
    retrieved_ids  bigint[] NOT NULL DEFAULT '{}',
    cited_ids      bigint[] NOT NULL DEFAULT '{}',
    invalid_citations text[] NOT NULL DEFAULT '{}',
    input_tokens   integer NOT NULL DEFAULT 0,
    output_tokens  integer NOT NULL DEFAULT 0,
    latency_ms     integer NOT NULL DEFAULT 0,
    stop_reason    text,
    rating         smallint
);
