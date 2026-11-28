-- This slice's projection of sessions (from session.* events, ADR 0002).
CREATE TABLE grill_sessions (
    session_id TEXT PRIMARY KEY,
    phase TEXT NOT NULL,
    repo_path TEXT NOT NULL,
    adr_path TEXT,
    completed_at TEXT
);

CREATE TABLE grill_rounds (
    session_id TEXT NOT NULL,
    number INTEGER NOT NULL,
    title TEXT,
    intro TEXT NOT NULL,
    created_at TEXT NOT NULL,
    submitted_at TEXT,
    PRIMARY KEY (session_id, number)
);

CREATE TABLE grill_questions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    round INTEGER NOT NULL,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    kind TEXT NOT NULL,
    choices TEXT NOT NULL,      -- JSON array
    recommended TEXT NOT NULL,  -- JSON array
    why TEXT,
    FOREIGN KEY (session_id, round) REFERENCES grill_rounds (session_id, number)
);

CREATE INDEX grill_questions_round ON grill_questions (session_id, round, position);

CREATE TABLE grill_answers (
    question_id TEXT PRIMARY KEY REFERENCES grill_questions (id),
    choices TEXT NOT NULL,      -- JSON array
    text TEXT NOT NULL,
    delegated INTEGER NOT NULL,
    answered_at TEXT NOT NULL
);
