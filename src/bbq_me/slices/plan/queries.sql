-- name: plan_session
SELECT session_id, title, phase, repo_path FROM plan_sessions WHERE session_id = :session_id;

-- name: upsert_plan_session
INSERT INTO plan_sessions (session_id, title, phase, repo_path)
VALUES (:session_id, :title, :phase, :repo_path)
ON CONFLICT (session_id) DO UPDATE SET
    title = excluded.title, phase = excluded.phase, repo_path = excluded.repo_path;

-- name: revisions
SELECT session_id, number, title, overview, source, note, created_at, approved_at, author, approved_by
FROM plan_revisions WHERE session_id = :session_id ORDER BY number;

-- name: revision
SELECT session_id, number, title, overview, source, note, created_at, approved_at, author, approved_by
FROM plan_revisions WHERE session_id = :session_id AND number = :number;

-- name: latest_revision
SELECT session_id, number, title, overview, source, note, created_at, approved_at, author, approved_by
FROM plan_revisions WHERE session_id = :session_id ORDER BY number DESC LIMIT 1;

-- name: upsert_revision
INSERT INTO plan_revisions (session_id, number, title, overview, source, note, created_at, approved_at, author, approved_by)
VALUES (:session_id, :number, :title, :overview, :source, :note, :created_at, :approved_at, :author, :approved_by)
ON CONFLICT (session_id, number) DO UPDATE SET
    title = excluded.title, overview = excluded.overview, source = excluded.source, note = excluded.note,
    created_at = excluded.created_at, approved_at = excluded.approved_at,
    author = excluded.author, approved_by = excluded.approved_by;

-- name: delete_steps
DELETE FROM plan_steps WHERE session_id = :session_id AND revision = :revision;

-- name: insert_step
INSERT INTO plan_steps (session_id, revision, position, key, title, summary, depends, risk, effort, lines, impacts, sections, skipped, gate)
VALUES (:session_id, :revision, :position, :key, :title, :summary, :depends, :risk, :effort, :lines, :impacts, :sections, :skipped, :gate);

-- name: steps
SELECT key, title, summary, depends, risk, effort, lines, impacts, sections, skipped, gate
FROM plan_steps WHERE session_id = :session_id AND revision = :revision ORDER BY position;

-- name: comment_counts
SELECT step_key, open_threads FROM plan_comment_counts WHERE session_id = :session_id;

-- name: add_comment_count
INSERT INTO plan_comment_counts (session_id, step_key, open_threads)
VALUES (:session_id, :step_key, :delta)
ON CONFLICT (session_id, step_key) DO UPDATE SET
    open_threads = plan_comment_counts.open_threads + excluded.open_threads;
