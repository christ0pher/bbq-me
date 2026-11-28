-- Who the session waits for (answers to a round, approval of the plan); NULL = the agent works.
ALTER TABLE sessions ADD COLUMN waiting_for TEXT;
