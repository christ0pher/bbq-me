-- Who wrote a `user` comment (ADR 0011): the actor, `Name <email>`. NULL for agent
-- replies and for comments written before names existed. `author` stays user | agent.
ALTER TABLE comments ADD COLUMN author_name TEXT;
