-- Who paused the execution (ADR 0011): the actor, `Name <email>`. NULL at a review gate.
ALTER TABLE exec_sessions ADD COLUMN paused_by TEXT;
