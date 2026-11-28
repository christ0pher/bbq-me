-- One question at a time (ADR 0005, revised): questions get a session-wide order
-- (follow-ups are inserted after the question they follow) and every answer is
-- sent on its own; the agent reads new answers as they arrive.
ALTER TABLE grill_questions ADD COLUMN sort_key DOUBLE PRECISION;
ALTER TABLE grill_questions ADD COLUMN follows TEXT;
UPDATE grill_questions SET sort_key = round * 1000 + position;

ALTER TABLE grill_answers ADD COLUMN sent_at TEXT;
ALTER TABLE grill_answers ADD COLUMN read_at TEXT;
ALTER TABLE grill_answers ADD COLUMN changes INTEGER NOT NULL DEFAULT 0; -- times the user changed a sent answer
-- Answers of rounds submitted the old way were sent, and read by the agent's wait.
UPDATE grill_answers SET sent_at = (
    SELECT r.submitted_at
    FROM grill_questions q JOIN grill_rounds r ON r.session_id = q.session_id AND r.number = q.round
    WHERE q.id = grill_answers.question_id
);
UPDATE grill_answers SET read_at = sent_at;

CREATE INDEX grill_questions_order ON grill_questions (session_id, sort_key);
