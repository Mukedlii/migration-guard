# MigrationGuard for Django

Helps Django teams catch risky database migrations **before** deploy — with
deterministic rules and actually executed DDL timing, not an LLM opinion.

A bad migration can lock a production table or break old code during the
deploy window. MigrationGuard checks every migration in the PR and blocks
the dangerous ones with a concrete expand–contract fix.

## What the free slice does today

- Parses Django migration files (AST, no Django import, zero dependencies).
- Flags dangerous operations:
  - `AddField` NOT NULL without a default
  - `AddIndex` without `CONCURRENTLY` (write lock during the build)
  - `AddIndexConcurrently` inside an atomic migration (will fail)
  - `RemoveField`, `DeleteModel`, `RenameField`/`RenameModel`
  - `AlterField` tightening, `RunPython` data migrations
  - `RunSQL` patterns: non-concurrent `CREATE INDEX`, `DROP`, unbatched `UPDATE`, `SET NOT NULL`
- **Executes the equivalent DDL** on an ephemeral database with a synthetic
  table (default 50,000 rows) and reports measured timings. Default engine
  is ephemeral SQLite (labelled in every report — a relative signal, not a
  Postgres lock measurement). Set `DATABASE_URL` to a Postgres instance with
  `psycopg` installed to time on Postgres instead.
- Exit code `1` on any danger finding — usable as a required PR check.
- Output as text, Markdown (PR comment / step summary), or JSON.

It helps you catch risky migrations. It does not guarantee a safe migration.

## Quick start

```bash
PYTHONPATH=src python3 -m migration_guard.cli check path/to/migrations/0002_*.py
PYTHONPATH=src python3 -m migration_guard.cli check examples/dangerous/0002_risky_changes.py --format markdown
```

GitHub Action:

```yaml
- uses: Mukedlii/migration-guard@v0
  with:
    paths: "*/migrations"
```

See [`examples/demo-report.md`](examples/demo-report.md) for a real generated
report on the sample migrations (one dangerous, one safe).

## Why Django first

Rails already has the excellent free `strong_migrations`; Django's existing
linters are static-only. The gap this fills is framework-specific rules plus
executed timing in the PR. Other frameworks are a later decision, driven by
demand.

## Pro (planned, not built yet)

Pro is planned at **$29/team/month**: PR-check integration as a hosted bot,
lock measurement against your real schema shape, team rule packs, and team
reports. **Pro does not exist yet** and is only built if demand is proven.
Pre-orders/waitlist: see the landing page. Pre-order terms: full automatic
refund if Pro is not built and delivered by **31 March 2027**; a pre-order
covers the first period from delivery, with no automatic renewal on the
pre-order. The free slice above works on its own either way.

## Validation gate (internal)

- Gate: **≥5 payment-intent signals within 3 weeks** of launch
  (waitlist emails + pre-orders), otherwise stop — no Pro build.
- Math: $29/team/month → **2 teams ≈ 20k Ft/month, 14 teams ≈ 150k Ft/month**.
- Built: free CLI + GitHub Action, rule set, executed DDL timing
  (SQLite ephemeral verified; Postgres path implemented, needs a live
  Postgres to verify), sample migrations, generated demo report, tests.
- Not built: hosted PR bot, real-schema lock measurement, rule packs,
  team reports, billing. GitHub Marketplace paid plans need 100 installs
  and a verified org, so launch is free slice + own checkout.

## Tests

```bash
python3 -m unittest discover -s tests
```

MIT licensed.
