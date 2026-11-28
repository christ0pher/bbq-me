-- ADR 0012: how far the planned files are. A linked commit keeps the paths it changes
-- (JSON array; NULL: linked before, filled from its stored diff when the server starts).
-- The session keeps the planned files of the step at work that have uncommitted changes
-- (JSON array), as the server at its home last read the working tree.
ALTER TABLE exec_commits ADD COLUMN files TEXT;
ALTER TABLE exec_sessions ADD COLUMN changing TEXT NOT NULL DEFAULT '[]';
