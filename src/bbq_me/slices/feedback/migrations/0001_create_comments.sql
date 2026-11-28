CREATE TABLE comments (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    target TEXT NOT NULL,       -- adr | plan | plan:step:<key> | exec:commit:<sha> | exec:line:<sha>:<side>:<line>:<file>
    label TEXT NOT NULL,        -- what the user saw: step title, file:line, ...
    quote TEXT,                 -- e.g. the diff line commented on
    body TEXT NOT NULL,
    author TEXT NOT NULL,       -- user | agent
    parent_id TEXT REFERENCES comments (id),
    created_at TEXT NOT NULL,
    read_at TEXT,               -- when the agent fetched it (user comments only)
    resolved_at TEXT
);

CREATE INDEX comments_session ON comments (session_id, created_at);
CREATE INDEX comments_target ON comments (session_id, target);
