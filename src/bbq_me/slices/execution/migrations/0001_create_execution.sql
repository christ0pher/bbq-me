-- This slice's projection of the session and the approved plan (ADR 0002).
CREATE TABLE exec_sessions (
    session_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    repo_path TEXT NOT NULL,
    branch TEXT,
    phase TEXT NOT NULL,
    plan_revision INTEGER,
    approved_at TEXT
);

CREATE TABLE exec_steps (
    session_id TEXT NOT NULL,
    key TEXT NOT NULL,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    depends TEXT NOT NULL,      -- JSON array
    impacts TEXT NOT NULL,      -- JSON array
    status TEXT NOT NULL,       -- pending | in_progress | done | blocked | skipped
    note TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (session_id, key)
);

CREATE TABLE exec_commits (
    session_id TEXT NOT NULL,
    sha TEXT NOT NULL,
    step_key TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    author TEXT NOT NULL,
    committed_at TEXT NOT NULL,
    linked_by TEXT NOT NULL,    -- cli | trailer
    linked_at TEXT NOT NULL,
    PRIMARY KEY (session_id, sha)
);

-- Diff lines with open comment threads (projection of feedback.* events).
CREATE TABLE exec_line_comments (
    session_id TEXT NOT NULL,
    sha TEXT NOT NULL,
    marker TEXT NOT NULL,       -- path:side:line
    open_threads INTEGER NOT NULL,
    PRIMARY KEY (session_id, sha, marker)
);
