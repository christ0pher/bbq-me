-- name: insert_session
INSERT INTO sessions (id, title, repo_path, branch, phase, claude_session_id, created_at, updated_at, project, owner, home)
VALUES (:id, :title, :repo_path, :branch, :phase, :claude_session_id, :created_at, :updated_at, :project, :owner, :home);

-- name: update_session
UPDATE sessions
SET title = :title, repo_path = :repo_path, branch = :branch, phase = :phase, updated_at = :updated_at
WHERE id = :id;

-- name: session_by_id
SELECT id, title, repo_path, branch, phase, waiting_for, waiting_by, open_comments, claude_session_id, created_at, updated_at,
       project, owner, home
FROM sessions
WHERE id = :id;

-- name: list_sessions
SELECT id, title, repo_path, branch, phase, waiting_for, waiting_by, open_comments, claude_session_id, created_at, updated_at,
       project, owner, home
FROM sessions
ORDER BY updated_at DESC
LIMIT :limit;

-- name: current_session
SELECT id, title, repo_path, branch, phase, waiting_for, waiting_by, open_comments, claude_session_id, created_at, updated_at,
       project, owner, home
FROM sessions
WHERE phase <> 'done'
  -- ADR 0011: the latest open session of this person (in this project); NULL: not filled in yet.
  AND (owner = :owner OR owner IS NULL)
  AND (CAST(:project AS TEXT) IS NULL OR project = :project)
ORDER BY updated_at DESC
LIMIT 1;

-- name: set_waiting_for
UPDATE sessions SET waiting_for = :waiting_for, waiting_by = :waiting_by WHERE id = :id;

-- name: add_open_comments
UPDATE sessions
SET open_comments = CASE WHEN open_comments + :delta < 0 THEN 0 ELSE open_comments + :delta END
WHERE id = :id;

-- name: incomplete_sessions
SELECT id, title, repo_path, branch, phase, waiting_for, waiting_by, open_comments, claude_session_id, created_at, updated_at,
       project, owner, home
FROM sessions
WHERE project IS NULL OR owner IS NULL OR home IS NULL;

-- name: set_project_owner_home
UPDATE sessions SET project = :project, owner = :owner, home = :home WHERE id = :id;
