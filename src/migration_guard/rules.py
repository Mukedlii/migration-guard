"""Dangerous-operation rules for Django migrations on Postgres.

Severity: danger = can lock or break a live table; warn = review before deploy.
Wording is deliberately "helps you catch", never a safety guarantee.
"""
import re
from dataclasses import dataclass


@dataclass
class Finding:
    severity: str  # danger | warn | info
    rule: str
    operation: str
    message: str
    suggestion: str


def check(mig):
    findings = []
    for op in mig.operations:
        model = op.kwargs.get("model_name") or op.kwargs.get("name") or "?"
        fname = op.kwargs.get("name") if op.name in ("AddField", "RemoveField", "AlterField", "RenameField") else None
        target = f"{model}.{fname}" if fname else str(model)

        if op.name == "AddField":
            null = op.field_kwargs.get("null")
            has_default = "default" in op.field_kwargs
            if null is not True and not has_default:
                findings.append(Finding(
                    "danger", "add-field-not-null-no-default", op.name,
                    f"AddField {target}: NOT NULL without a default rewrites/locks the table on Postgres and fails on existing rows in older Django versions.",
                    "Expand–contract: add the column nullable (or with a database default), backfill in batches, then set NOT NULL in a later migration."))
            elif has_default and op.field_kwargs.get("default") is not None:
                findings.append(Finding(
                    "info", "add-field-with-default", op.name,
                    f"AddField {target}: constant default is a fast metadata change on Postgres 11+.",
                    "No action needed for the default itself; check the backfill plan if the value must differ per row."))

        elif op.name == "AddIndex":
            findings.append(Finding(
                "danger", "add-index-not-concurrent", op.name,
                f"AddIndex on {model}: a plain CREATE INDEX takes a write lock for the whole build; on a large table that blocks writes.",
                "Use AddIndexConcurrently (django.contrib.postgres.operations) with atomic = False in the migration."))
        elif op.name == "AddIndexConcurrently":
            if mig.atomic:
                findings.append(Finding(
                    "danger", "concurrent-index-atomic", op.name,
                    f"AddIndexConcurrently on {model} inside an atomic migration will fail: CREATE INDEX CONCURRENTLY cannot run in a transaction.",
                    "Set atomic = False on the migration class."))
            else:
                findings.append(Finding(
                    "info", "add-index-concurrent", op.name,
                    f"AddIndexConcurrently on {model} with atomic = False: builds without a long write lock.",
                    "Keep it in its own migration so a failed build is easy to retry."))

        elif op.name == "RemoveField":
            findings.append(Finding(
                "danger", "remove-field", op.name,
                f"RemoveField {target}: old code still running during deploy will error on the missing column.",
                "Expand–contract: stop reading/writing the field and deploy first, remove the column in a later release."))
        elif op.name == "DeleteModel":
            findings.append(Finding(
                "danger", "delete-model", op.name,
                f"DeleteModel {model}: drops the table; old code and rollbacks break immediately.",
                "Remove usage and deploy first; drop the table in a later release after a backup check."))
        elif op.name in ("RenameField", "RenameModel"):
            findings.append(Finding(
                "danger", "rename", op.name,
                f"{op.name} on {target}: a rename breaks old code running during the deploy window.",
                "Expand–contract: add the new name, dual-write/backfill, switch reads, then remove the old name later."))
        elif op.name == "AlterField":
            if op.field_kwargs.get("null") is False:
                findings.append(Finding(
                    "warn", "alter-field-not-null", op.name,
                    f"AlterField {target}: tightening to NOT NULL scans the table under lock and fails if NULLs exist.",
                    "Add a NOT VALID check constraint first, validate it, then set NOT NULL."))
            else:
                findings.append(Finding(
                    "warn", "alter-field", op.name,
                    f"AlterField {target}: type/constraint changes can rewrite the table under an ACCESS EXCLUSIVE lock.",
                    "Check the generated SQL (sqlmigrate) and consider a new column + backfill for type changes."))
        elif op.name == "RunSQL":
            sql = op.raw_sql or ""
            findings.extend(_check_sql(sql))
        elif op.name == "RunPython":
            findings.append(Finding(
                "warn", "run-python", op.name,
                "RunPython data migration: row-by-row Python updates can hold locks and run long on large tables.",
                "Batch updates by primary key range and keep the schema change in a separate migration."))
    return findings


def _check_sql(sql):
    out = []
    upper = sql.upper()
    if re.search(r"CREATE\s+(UNIQUE\s+)?INDEX(?!\s+CONCURRENTLY)", upper):
        out.append(Finding("danger", "sql-create-index", "RunSQL",
                           "RunSQL CREATE INDEX without CONCURRENTLY blocks writes during the build.",
                           "Use CREATE INDEX CONCURRENTLY and run it outside a transaction (atomic = False)."))
    if "DROP TABLE" in upper or "DROP COLUMN" in upper:
        out.append(Finding("danger", "sql-drop", "RunSQL",
                           "RunSQL drops a table/column; old code and rollbacks break immediately.",
                           "Expand–contract: remove usage first, drop in a later release."))
    if re.search(r"\bUPDATE\b", upper) and "WHERE" not in upper:
        out.append(Finding("warn", "sql-update-no-where", "RunSQL",
                           "RunSQL UPDATE without WHERE touches every row in one transaction.",
                           "Batch by primary key range with commits between batches."))
    if "ALTER TABLE" in upper and "SET NOT NULL" in upper:
        out.append(Finding("warn", "sql-set-not-null", "RunSQL",
                           "SET NOT NULL scans the table under lock.",
                           "Add a NOT VALID check constraint, validate, then set NOT NULL."))
    return out
