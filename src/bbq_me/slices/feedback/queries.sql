-- name: insert_comment
INSERT INTO comments (id, session_id, target, label, quote, body, author, author_name, parent_id, created_at, read_at, resolved_at)
VALUES (:id, :session_id, :target, :label, :quote, :body, :author, :author_name, :parent_id, :created_at, :read_at, :resolved_at);

-- name: comment
SELECT id, session_id, target, label, quote, body, author, author_name, parent_id, created_at, read_at, resolved_at
FROM comments WHERE id = :id AND session_id = :session_id;

-- name: comments
SELECT id, session_id, target, label, quote, body, author, author_name, parent_id, created_at, read_at, resolved_at
FROM comments WHERE session_id = :session_id ORDER BY created_at, id;

-- name: comments_for_target
SELECT id, session_id, target, label, quote, body, author, author_name, parent_id, created_at, read_at, resolved_at
FROM comments WHERE session_id = :session_id AND target = :target ORDER BY created_at, id;

-- name: unread
SELECT id, session_id, target, label, quote, body, author, author_name, parent_id, created_at, read_at, resolved_at
FROM comments WHERE session_id = :session_id AND author = 'user' AND read_at IS NULL ORDER BY created_at, id;

-- name: mark_read
UPDATE comments SET read_at = :read_at WHERE id = :id;

-- name: set_resolved
UPDATE comments SET resolved_at = :resolved_at WHERE id = :id;

-- name: comments_with_prefix
SELECT id, session_id, target, label, quote, body, author, author_name, parent_id, created_at, read_at, resolved_at
FROM comments
WHERE session_id = :session_id AND substr(target, 1, length(CAST(:prefix AS TEXT))) = :prefix
ORDER BY created_at, id;
