# Persistent storage on Northflank

Before redeploying, back up the running SQLite database using sqlite3.Connection.backup (not a raw copy of a live database). The existing default is /tmp/intocables_matches.sqlite3. Store the backup securely outside the container; it contains account hashes and private data.

1. Attach a persistent volume to the los-intocables-fc service at /persist (one replica).
2. Restore the backup to /persist/intocables.sqlite3 before accepting new writes. If there is no existing data to recover, the application creates the database automatically.
3. Set MATCHES_DB_PATH=/persist/intocables.sqlite3 and a strong stable ADMIN_SESSION_SECRET in Northflank environment variables.
4. Verify permissions, deploy, create a test account and tournament, restart, and verify both still exist. Back up regularly.

The database includes users, captain links, tournament links, tournament payloads, reports, EA match IDs, roster state, portraits and match history. A persistent volume is not itself a backup. Do not commit the database or secrets to GitHub. If the previous container was deleted, its temporary data may be unrecoverable.
