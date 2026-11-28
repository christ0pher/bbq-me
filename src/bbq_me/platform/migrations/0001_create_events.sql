-- The event outbox (ADR 0003): every state change writes its event in the same
-- transaction. Slices react to events (same transaction), the change feed
-- streams them to the UI (SSE) and the CLI (`watch`, `wait`).
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    topic TEXT NOT NULL,
    session_id TEXT,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX events_session_id ON events (session_id, id);
