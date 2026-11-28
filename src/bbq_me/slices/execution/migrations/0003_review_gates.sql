-- Review gates (ADR 0008): the execution pauses after a gated step until the user resumes.
ALTER TABLE exec_steps ADD COLUMN gate INTEGER NOT NULL DEFAULT 0;
-- Key of the gate that paused the execution; NULL while running or paused by the user.
ALTER TABLE exec_sessions ADD COLUMN paused_after TEXT;
