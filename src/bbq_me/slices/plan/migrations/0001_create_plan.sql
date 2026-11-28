-- This slice's projection of sessions (from session.* events, ADR 0002).
CREATE TABLE plan_sessions (
    session_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    phase TEXT NOT NULL,
    repo_path TEXT NOT NULL
);

CREATE TABLE plan_revisions (
    session_id TEXT NOT NULL,
    number INTEGER NOT NULL,
    title TEXT NOT NULL,
    overview TEXT NOT NULL,
    source TEXT NOT NULL,       -- agent | user
    note TEXT NOT NULL,
    created_at TEXT NOT NULL,
    approved_at TEXT,
    PRIMARY KEY (session_id, number)
);

CREATE TABLE plan_steps (
    session_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    position INTEGER NOT NULL,
    key TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    depends TEXT NOT NULL,      -- JSON array of keys
    risk TEXT,
    effort TEXT,
    impacts TEXT NOT NULL,      -- JSON array of {path, change, description}
    sections TEXT NOT NULL,     -- JSON array of {name, body}
    skipped INTEGER NOT NULL,
    PRIMARY KEY (session_id, revision, key),
    FOREIGN KEY (session_id, revision) REFERENCES plan_revisions (session_id, number)
);

-- Open comment threads per step (projection of feedback.* events).
CREATE TABLE plan_comment_counts (
    session_id TEXT NOT NULL,
    step_key TEXT NOT NULL,
    open_threads INTEGER NOT NULL,
    PRIMARY KEY (session_id, step_key)
);
