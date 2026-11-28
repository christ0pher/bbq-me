-- The user may pause the execution to comment (ADR 0007); NULL = running.
ALTER TABLE exec_sessions ADD COLUMN paused_at TEXT;
