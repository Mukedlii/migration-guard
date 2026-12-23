import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from migration_guard.cli import main
from migration_guard.executor import run_timings
from migration_guard.parser import parse_migration
from migration_guard.report import render_json, render_markdown, verdict
from migration_guard.rules import check

ROOT = os.path.join(os.path.dirname(__file__), "..")
DANGEROUS = os.path.join(ROOT, "examples", "dangerous", "0002_risky_changes.py")
SAFE = os.path.join(ROOT, "examples", "safe", "0002_add_slug.py")


def write_migration(body):
    fh = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False)
    fh.write(textwrap.dedent(body))
    fh.close()
    return fh.name


class ParserTests(unittest.TestCase):
    def test_parses_operations_and_atomic(self):
        mig = parse_migration(SAFE)
        self.assertFalse(mig.atomic)
        self.assertEqual([op.name for op in mig.operations], ["AddField", "AddIndexConcurrently"])

    def test_parses_field_kwargs(self):
        mig = parse_migration(DANGEROUS)
        add = mig.operations[0]
        self.assertEqual(add.field_type, "CharField")
        self.assertEqual(add.field_kwargs.get("max_length"), 32)
        self.assertNotIn("null", add.field_kwargs)


class RuleTests(unittest.TestCase):
    def test_dangerous_example_blocks(self):
        findings = check(parse_migration(DANGEROUS))
        rules = {f.rule for f in findings}
        self.assertIn("add-field-not-null-no-default", rules)
        self.assertIn("add-index-not-concurrent", rules)
        self.assertIn("remove-field", rules)
        self.assertIn("rename", rules)
        self.assertEqual(verdict(findings), "BLOCK")

    def test_safe_example_ok(self):
        findings = check(parse_migration(SAFE))
        self.assertFalse([f for f in findings if f.severity == "danger"])
        self.assertEqual(verdict(findings), "OK")

    def test_concurrent_index_atomic_is_danger(self):
        path = write_migration("""
            from django.contrib.postgres.operations import AddIndexConcurrently
            from django.db import migrations, models
            class Migration(migrations.Migration):
                operations = [AddIndexConcurrently(model_name="order",
                    index=models.Index(fields=["slug"], name="x"))]
        """)
        findings = check(parse_migration(path))
        self.assertIn("concurrent-index-atomic", {f.rule for f in findings})

    def test_add_field_with_default_is_info(self):
        path = write_migration("""
            from django.db import migrations, models
            class Migration(migrations.Migration):
                operations = [migrations.AddField(model_name="order", name="flag",
                    field=models.BooleanField(default=False))]
        """)
        findings = check(parse_migration(path))
        self.assertEqual([(f.severity, f.rule) for f in findings], [("info", "add-field-with-default")])

    def test_runsql_dangerous_patterns(self):
        path = write_migration("""
            from django.db import migrations
            class Migration(migrations.Migration):
                operations = [migrations.RunSQL("CREATE INDEX idx ON shop_order (status);")]
        """)
        findings = check(parse_migration(path))
        self.assertIn("sql-create-index", {f.rule for f in findings})

    def test_delete_model_and_runpython(self):
        path = write_migration("""
            from django.db import migrations
            class Migration(migrations.Migration):
                operations = [migrations.DeleteModel(name="Legacy"),
                              migrations.RunPython(migrations.RunPython.noop)]
        """)
        rules = {f.rule for f in check(parse_migration(path))}
        self.assertIn("delete-model", rules)
        self.assertIn("run-python", rules)


class ExecutorTests(unittest.TestCase):
    def test_timings_execute_on_synthetic_table(self):
        timings = run_timings(parse_migration(DANGEROUS), rows=2000)
        self.assertTrue(timings)
        executed = [t for t in timings if t.millis >= 0]
        self.assertTrue(executed)
        self.assertTrue(all(t.engine == "sqlite-ephemeral" for t in timings))


class CliAndReportTests(unittest.TestCase):
    def test_cli_exit_codes(self):
        self.assertEqual(main(["check", DANGEROUS, "--rows", "500"]), 1)
        self.assertEqual(main(["check", SAFE, "--rows", "500"]), 0)

    def test_markdown_and_json_render(self):
        mig = parse_migration(DANGEROUS)
        findings, timings = check(mig), run_timings(mig, rows=500)
        md = render_markdown(DANGEROUS, findings, timings)
        self.assertIn("BLOCK", md)
        self.assertIn("does not guarantee", md)
        self.assertIn('"verdict": "BLOCK"', render_json(DANGEROUS, findings, timings))


if __name__ == "__main__":
    unittest.main()
