## MigrationGuard report — `examples/dangerous/0002_risky_changes.py`

**Verdict: BLOCK**

| Severity | Operation | Finding | Suggested fix |
|---|---|---|---|
| danger | AddField | AddField order.tracking_code: NOT NULL without a default rewrites/locks the table on Postgres and fails on existing rows in older Django versions. | Expand–contract: add the column nullable (or with a database default), backfill in batches, then set NOT NULL in a later migration. |
| danger | AddIndex | AddIndex on order: a plain CREATE INDEX takes a write lock for the whole build; on a large table that blocks writes. | Use AddIndexConcurrently (django.contrib.postgres.operations) with atomic = False in the migration. |
| danger | RemoveField | RemoveField order.legacy_note: old code still running during deploy will error on the missing column. | Expand–contract: stop reading/writing the field and deploy first, remove the column in a later release. |
| danger | RenameField | RenameField on order: a rename breaks old code running during the deploy window. | Expand–contract: add the new name, dual-write/backfill, switch reads, then remove the old name later. |

Executed DDL timing on a synthetic table (relative signal, engine labelled):

| Operation | Time | Rows | Engine |
|---|---:|---:|---|
| AddField | 0.25 ms | 50000 | sqlite-ephemeral |
| AddIndex | 19.34 ms | 50000 | sqlite-ephemeral |
| RemoveField | 29.93 ms | 50000 | sqlite-ephemeral |

_MigrationGuard helps you catch risky migrations before deploy. It does not guarantee a safe migration._
## MigrationGuard report — `examples/safe/0002_add_slug.py`

**Verdict: OK**

| Severity | Operation | Finding | Suggested fix |
|---|---|---|---|
| info | AddIndexConcurrently | AddIndexConcurrently on order with atomic = False: builds without a long write lock. | Keep it in its own migration so a failed build is easy to retry. |

Executed DDL timing on a synthetic table (relative signal, engine labelled):

| Operation | Time | Rows | Engine |
|---|---:|---:|---|
| AddField | 0.18 ms | 50000 | sqlite-ephemeral |
| AddIndexConcurrently | 16.41 ms | 50000 | sqlite-ephemeral |

_MigrationGuard helps you catch risky migrations before deploy. It does not guarantee a safe migration._
