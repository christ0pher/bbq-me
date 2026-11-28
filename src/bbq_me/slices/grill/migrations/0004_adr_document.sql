-- The ADR as a document (ADR 0009): what the agent registered and each rewrite, to mark the lines
-- a revision changed; and the lines with open comment threads (projection of feedback.* events).
CREATE TABLE grill_adr_revisions (
    session_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, revision)
);

CREATE TABLE grill_adr_comments (
    session_id TEXT NOT NULL,
    marker TEXT NOT NULL,       -- <line>:<anchor of the line's text>
    open_threads INTEGER NOT NULL,
    PRIMARY KEY (session_id, marker)
);
