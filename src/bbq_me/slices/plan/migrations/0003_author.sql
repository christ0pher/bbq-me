-- Who made a user revision and who approved (ADR 0011): the actor, `Name <email>`.
-- NULL for agent revisions and for anything done before names existed.
ALTER TABLE plan_revisions ADD COLUMN author TEXT;
ALTER TABLE plan_revisions ADD COLUMN approved_by TEXT;
