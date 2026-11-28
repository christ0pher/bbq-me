-- name: grill_session
SELECT session_id, phase, repo_path, adr_path, completed_at FROM grill_sessions WHERE session_id = :session_id;

-- name: upsert_grill_session
INSERT INTO grill_sessions (session_id, phase, repo_path, adr_path, completed_at)
VALUES (:session_id, :phase, :repo_path, :adr_path, :completed_at)
ON CONFLICT (session_id) DO UPDATE SET
    phase = excluded.phase,
    repo_path = excluded.repo_path,
    adr_path = excluded.adr_path,
    completed_at = excluded.completed_at;

-- name: rounds
SELECT session_id, number, title, intro, created_at, submitted_at
FROM grill_rounds WHERE session_id = :session_id ORDER BY number;

-- name: insert_round
INSERT INTO grill_rounds (session_id, number, title, intro, created_at, submitted_at)
VALUES (:session_id, :number, :title, :intro, :created_at, :submitted_at);

-- name: insert_question
INSERT INTO grill_questions
    (id, session_id, round, position, sort_key, follows, title, body, context, sources, kind, choices, recommended, why)
VALUES
    (:id, :session_id, :round, :position, :sort_key, :follows, :title, :body, :context, :sources, :kind, :choices,
     :recommended, :why);

-- name: questions
SELECT id, session_id, round, position, sort_key, follows, title, body, context, sources, kind, choices, recommended, why
FROM grill_questions WHERE session_id = :session_id ORDER BY sort_key;

-- name: question
SELECT id, session_id, round, position, sort_key, follows, title, body, context, sources, kind, choices, recommended, why
FROM grill_questions WHERE id = :id AND session_id = :session_id;

-- name: answers
SELECT a.question_id, a.choices, a.text, a.delegated, a.answered_at, a.sent_at, a.read_at, a.changes,
       a.answered_by
FROM grill_answers a JOIN grill_questions q ON q.id = a.question_id
WHERE q.session_id = :session_id;

-- name: upsert_answer
INSERT INTO grill_answers (question_id, choices, text, delegated, answered_at, sent_at, read_at, changes, answered_by)
VALUES (:question_id, :choices, :text, :delegated, :answered_at, :sent_at, :read_at, :changes, :answered_by)
ON CONFLICT (question_id) DO UPDATE SET
    choices = excluded.choices,
    text = excluded.text,
    delegated = excluded.delegated,
    answered_at = excluded.answered_at,
    sent_at = excluded.sent_at,
    read_at = excluded.read_at,
    changes = excluded.changes,
    answered_by = excluded.answered_by;

-- name: mark_read
UPDATE grill_answers SET read_at = :read_at WHERE question_id = :question_id;

-- name: adr_revisions
SELECT session_id, revision, content, created_at
FROM grill_adr_revisions WHERE session_id = :session_id ORDER BY revision;

-- name: insert_adr_revision
INSERT INTO grill_adr_revisions (session_id, revision, content, created_at)
VALUES (:session_id, :revision, :content, :created_at);

-- name: adr_comments
SELECT marker FROM grill_adr_comments WHERE session_id = :session_id AND open_threads > 0;

-- name: add_adr_comment
INSERT INTO grill_adr_comments (session_id, marker, open_threads)
VALUES (:session_id, :marker, :delta)
ON CONFLICT (session_id, marker) DO UPDATE SET
    open_threads = grill_adr_comments.open_threads + excluded.open_threads;
