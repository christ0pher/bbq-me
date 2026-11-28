-- Background and sources for a question, shown on demand under the question.
ALTER TABLE grill_questions ADD COLUMN context TEXT NOT NULL DEFAULT '';
ALTER TABLE grill_questions ADD COLUMN sources TEXT NOT NULL DEFAULT '';
