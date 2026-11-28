-- ADR 0011: a linked commit keeps its diff, so a server without the repository shows it;
-- home says which server reads the repository (`host:/root`; NULL: from before).
ALTER TABLE exec_commits ADD COLUMN diff TEXT;
ALTER TABLE exec_sessions ADD COLUMN home TEXT;
