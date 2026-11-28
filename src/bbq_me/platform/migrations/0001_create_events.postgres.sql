-- See 0001_create_events.sql; only the id column differs.
CREATE TABLE events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind TEXT NOT NULL,
    topic TEXT NOT NULL,
    session_id TEXT,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX events_session_id ON events (session_id, id);
