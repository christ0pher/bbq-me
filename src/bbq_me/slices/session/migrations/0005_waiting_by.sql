-- Whose action made the session wait (ADR 0011): "Paused by Bob" instead of "Paused by you".
ALTER TABLE sessions ADD COLUMN waiting_by TEXT;
