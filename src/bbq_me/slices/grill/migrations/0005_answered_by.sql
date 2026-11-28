-- Who sent an answer (ADR 0011): the actor, `Name <email>`. NULL for answers sent before names existed.
ALTER TABLE grill_answers ADD COLUMN answered_by TEXT;
