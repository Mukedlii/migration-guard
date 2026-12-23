"""Report rendering: text, markdown, JSON."""
import json


def verdict(findings):
    if any(f.severity == "danger" for f in findings):
        return "BLOCK"
    if any(f.severity == "warn" for f in findings):
        return "REVIEW"
    return "OK"


def render_text(path, findings, timings):
    lines = [f"MigrationGuard report — {path}", f"Verdict: {verdict(findings)}", ""]
    for f in findings:
        lines.append(f"[{f.severity.upper()}] {f.operation} ({f.rule})")
        lines.append(f"  {f.message}")
        lines.append(f"  Fix: {f.suggestion}")
    if timings:
        lines.append("")
        lines.append("Executed DDL timing on synthetic table:")
        for t in timings:
            ms = f"{t.millis} ms" if t.millis >= 0 else "not executed"
            lines.append(f"  {t.operation}: {ms} @ {t.rows} rows ({t.engine}) {t.note}".rstrip())
    return "\n".join(lines) + "\n"


def render_markdown(path, findings, timings):
    lines = [f"## MigrationGuard report — `{path}`", "", f"**Verdict: {verdict(findings)}**", ""]
    if findings:
        lines += ["| Severity | Operation | Finding | Suggested fix |", "|---|---|---|---|"]
        for f in findings:
            lines.append(f"| {f.severity} | {f.operation} | {f.message} | {f.suggestion} |")
    else:
        lines.append("No dangerous operations found by the current rule set.")
    if timings:
        lines += ["", "Executed DDL timing on a synthetic table (relative signal, engine labelled):", "",
                  "| Operation | Time | Rows | Engine |", "|---|---:|---:|---|"]
        for t in timings:
            ms = f"{t.millis} ms" if t.millis >= 0 else "not executed"
            lines.append(f"| {t.operation} | {ms} | {t.rows} | {t.engine} |")
    lines += ["", "_MigrationGuard helps you catch risky migrations before deploy. It does not guarantee a safe migration._"]
    return "\n".join(lines) + "\n"


def render_json(path, findings, timings):
    return json.dumps({
        "file": path,
        "verdict": verdict(findings),
        "findings": [f.__dict__ for f in findings],
        "timings": [t.__dict__ for t in timings],
    }, indent=2) + "\n"
