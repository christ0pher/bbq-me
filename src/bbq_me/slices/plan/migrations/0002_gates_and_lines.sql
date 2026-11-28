-- Review gates and the agent's estimate of changed lines per step (ADR 0008).
ALTER TABLE plan_steps ADD COLUMN gate INTEGER NOT NULL DEFAULT 0;
ALTER TABLE plan_steps ADD COLUMN lines INTEGER;
