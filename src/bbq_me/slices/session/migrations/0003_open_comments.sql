-- Open comment threads of the session (projected from feedback events), for the Comments tab.
ALTER TABLE sessions ADD COLUMN open_comments INTEGER NOT NULL DEFAULT 0;
