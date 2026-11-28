-- Who caused an event (ADR 0011): `Name <email>`, `agent`, or NULL for the system.
ALTER TABLE events ADD COLUMN actor TEXT;
