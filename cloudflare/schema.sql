-- Optional persistent public cache for the hybrid deployment.
-- No credentials, account data or authenticated response bodies are stored here.
CREATE TABLE IF NOT EXISTS public_snapshots (
  path TEXT PRIMARY KEY NOT NULL,
  payload TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);
