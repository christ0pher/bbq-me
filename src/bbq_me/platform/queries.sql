-- name: insert_event
INSERT INTO events (kind, topic, session_id, payload, actor, created_at)
VALUES (:kind, :topic, :session_id, :payload, :actor, :created_at)
RETURNING id;

-- name: events_after
SELECT id, kind, session_id, payload, actor, created_at
FROM events
WHERE id > :after_id
  AND (CAST(:session_id AS TEXT) IS NULL OR session_id = :session_id)
ORDER BY id
LIMIT :limit;

-- name: last_event_id
SELECT COALESCE(MAX(id), 0) FROM events;
