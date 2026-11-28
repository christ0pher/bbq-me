-- ADR 0011: the project (normalised git remote, else the directory name), the owner
-- (the actor who started it) and the home (`host:/root` of the server that reads its
-- repository). Sessions from before get them from their server on its next start.
ALTER TABLE sessions ADD COLUMN project TEXT;
ALTER TABLE sessions ADD COLUMN owner TEXT;
ALTER TABLE sessions ADD COLUMN home TEXT;

CREATE INDEX sessions_owner_project ON sessions (owner, project, updated_at);
