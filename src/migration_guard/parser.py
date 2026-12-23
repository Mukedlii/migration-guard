"""Deterministic AST parser for Django migration files. No Django import needed."""
import ast
from dataclasses import dataclass, field as dc_field


@dataclass
class Operation:
    name: str
    kwargs: dict = dc_field(default_factory=dict)
    field_kwargs: dict = dc_field(default_factory=dict)
    field_type: str = ""
    raw_sql: str = ""


@dataclass
class MigrationFile:
    path: str
    atomic: bool = True
    operations: list = dc_field(default_factory=list)


def _const(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_const(e) for e in node.elts]
    return None


def _call_name(node):
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Attribute):
            return f.attr
        if isinstance(f, ast.Name):
            return f.id
    return ""


def _kwargs(node):
    out = {}
    for kw in node.keywords:
        if kw.arg:
            out[kw.arg] = _const(kw.value)
    return out


def parse_migration(path):
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    mig = MigrationFile(path=path)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ClassDef) and node.name == "Migration"):
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.Assign):
                continue
            target = stmt.targets[0]
            if not isinstance(target, ast.Name):
                continue
            if target.id == "atomic":
                val = _const(stmt.value)
                if isinstance(val, bool):
                    mig.atomic = val
            elif target.id == "operations" and isinstance(stmt.value, (ast.List, ast.Tuple)):
                for elt in stmt.value.elts:
                    name = _call_name(elt)
                    if not name:
                        continue
                    op = Operation(name=name, kwargs=_kwargs(elt))
                    for kw in elt.keywords:
                        if kw.arg == "field" and isinstance(kw.value, ast.Call):
                            op.field_type = _call_name(kw.value)
                            op.field_kwargs = _kwargs(kw.value)
                        if kw.arg == "sql":
                            v = _const(kw.value)
                            if isinstance(v, str):
                                op.raw_sql = v
                    if elt.args and name == "RunSQL":
                        v = _const(elt.args[0])
                        if isinstance(v, str):
                            op.raw_sql = v
                    mig.operations.append(op)
    return mig
