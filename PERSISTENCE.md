# Persistent storage on Northflank

Before redeploying, back up the running SQLite database using sqlite3.Connection.backup (not a raw copy of a live database). The existing default is /tmp/intocables_matches.sqlite3. Store the backup securely outside the container; it contains account hashes and private data.

1. Attach a persistent volume to the los-intocables-fc service at /persist (one replica).
2. Restore the backup to /persist/intocables.sqlite3 before accepting new writes. If there is no existing data to recover, the application creates the database automatically.
3. Set MATCHES_DB_PATH=/persist/intocables.sqlite3 and a strong stable ADMIN_SESSION_SECRET in Northflank environment variables.
4. Verify permissions, deploy, create a test account and tournament, restart, and verify both still exist. Back up regularly.

The database includes users, captain links, tournament links, tournament payloads, reports, EA match IDs, roster state, portraits and match history. A persistent volume is not itself a backup. Do not commit the database or secrets to GitHub. If the previous container was deleted, its temporary data may be unrecoverable.

## PostgreSQL cutover (Northflank)
Use the existing private PostgreSQL addon. Upload a consistent SQLite snapshot to
`public.intocables_sqlite_snapshots(snapshot_id, sha256, payload)` using the
SQLite online backup API; verify SQLite integrity and re-read the stored bytes
to verify their checksum. Keep the existing service running until this succeeds.

Configure the service with `DATABASE_URL` (or the addon's inherited
`POSTGRES_URI`), `REQUIRE_POSTGRES=1`, and the verified
`SQLITE_MIGRATION_SNAPSHOT_ID` for the first deployment. Never commit credentials.
The app restores into its isolated `intocables_app` PostgreSQL schema, checks
every imported row and commits a migration marker atomically. Later restarts
reuse the migrated PostgreSQL data rather than restoring the original snapshot.
The app refuses startup if PostgreSQL is required but missing or the initial
backup cannot be validated. Keep the Postgres addon backed up after cutover.

The inherited Northflank variable `NF_INTOCABLES_DB_POSTGRES_URI` is also supported.
Instead of restarting the old service to set a snapshot ID, an operator may
select the already verified snapshot through `public.intocables_migration_plan`
(id INTEGER PRIMARY KEY CHECK(id=1), snapshot_id TEXT NOT NULL). Startup
requires this explicit pointer or the environment variable and never guesses
which backup to import. Only the first successful migration uses the pointer.
