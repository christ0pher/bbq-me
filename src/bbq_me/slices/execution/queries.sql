-- name: exec_session
SELECT session_id, title, repo_path, branch, phase, plan_revision, approved_at, paused_at, paused_after, paused_by, home, changing
FROM exec_sessions WHERE session_id = :session_id;

-- name: executing_sessions
SELECT session_id, title, repo_path, branch, phase, plan_revision, approved_at, paused_at, paused_after, paused_by, home, changing
FROM exec_sessions WHERE phase = 'execute';

-- name: upsert_exec_session
INSERT INTO exec_sessions (session_id, title, repo_path, branch, phase, plan_revision, approved_at, paused_at, paused_after, paused_by, home, changing)
VALUES (:session_id, :title, :repo_path, :branch, :phase, :plan_revision, :approved_at, :paused_at, :paused_after, :paused_by, :home, :changing)
ON CONFLICT (session_id) DO UPDATE SET
    title = excluded.title, repo_path = excluded.repo_path, branch = excluded.branch, phase = excluded.phase,
    plan_revision = excluded.plan_revision, approved_at = excluded.approved_at, paused_at = excluded.paused_at,
    paused_after = excluded.paused_after, paused_by = excluded.paused_by, home = excluded.home,
    changing = excluded.changing;

-- name: steps
SELECT session_id, key, position, title, summary, depends, impacts, status, note, gate, updated_at
FROM exec_steps WHERE session_id = :session_id ORDER BY position;

-- name: upsert_step
INSERT INTO exec_steps (session_id, key, position, title, summary, depends, impacts, status, note, gate, updated_at)
VALUES (:session_id, :key, :position, :title, :summary, :depends, :impacts, :status, :note, :gate, :updated_at)
ON CONFLICT (session_id, key) DO UPDATE SET
    position = excluded.position, title = excluded.title, summary = excluded.summary, depends = excluded.depends,
    impacts = excluded.impacts, status = excluded.status, note = excluded.note, gate = excluded.gate,
    updated_at = excluded.updated_at;

-- name: commits
SELECT session_id, sha, step_key, subject, body, author, committed_at, linked_by, linked_at, files
FROM exec_commits WHERE session_id = :session_id ORDER BY committed_at, linked_at;

-- name: insert_commit
INSERT INTO exec_commits (session_id, sha, step_key, subject, body, author, committed_at, linked_by, linked_at, files)
VALUES (:session_id, :sha, :step_key, :subject, :body, :author, :committed_at, :linked_by, :linked_at, :files);

-- name: commits_without_files
SELECT c.session_id, c.sha, c.diff, s.repo_path, s.home
FROM exec_commits c JOIN exec_sessions s ON s.session_id = c.session_id
WHERE c.files IS NULL;

-- name: set_commit_files
UPDATE exec_commits SET files = :files WHERE session_id = :session_id AND sha = :sha;

-- name: line_comments
SELECT sha, marker FROM exec_line_comments WHERE session_id = :session_id AND open_threads > 0;

-- name: add_line_comment
INSERT INTO exec_line_comments (session_id, sha, marker, open_threads)
VALUES (:session_id, :sha, :marker, :delta)
ON CONFLICT (session_id, sha, marker) DO UPDATE SET
    open_threads = exec_line_comments.open_threads + excluded.open_threads;

-- name: set_commit_diff
UPDATE exec_commits SET diff = :diff WHERE session_id = :session_id AND sha = :sha;

-- name: commit_diff
SELECT diff FROM exec_commits WHERE session_id = :session_id AND sha = :sha;
