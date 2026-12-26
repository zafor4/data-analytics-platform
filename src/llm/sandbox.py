"""Task B2 — Sandboxed Python/pandas code execution namespace with AST security validation.

Security Rationale (Documented per Section 7.2):
Executing LLM-generated code carries code-injection, data-exfiltration, and host-compromise
risks. This module enforces defense-in-depth across three layers:

1. **Static AST Allowlist/Blocklist Inspection (`validate_code_ast`):**
   Parses the code into an Abstract Syntax Tree before execution and strictly blocks:
   - All `import` / `from ... import` statements (`ast.Import`, `ast.ImportFrom`)
   - Scope-escaping / structural constructs (`Global`, `Nonlocal`, `ClassDef`, `With`, `AsyncWith`)
   - Dunder attribute traversal (`__*__`) used in Python sandbox escapes (e.g., `__subclasses__`)
   - Forbidden builtins and system/network identifiers (`open`, `eval`, `exec`, `compile`,
     `__import__`, `getattr`, `setattr`, `delattr`, `globals`, `locals`, `os`, `sys`,
     `subprocess`, `socket`, `urllib`, `requests`, `httpx`, `pathlib`, `shutil`, `pickle`)
   - Dangerous pandas/numpy I/O & code-eval methods (`read_csv`, `read_parquet`, `read_html`,
     `to_csv`, `to_pickle`, `to_sql`, `eval`, `query`, `load`, `save`, `fromfile`)

2. **Restricted Execution Namespace (`SAFE_BUILTINS`):**
   Replaces `__builtins__` with a minimal allowlist of pure Python helper functions
   (`len`, `min`, `max`, `sum`, `round`, `sorted`, `abs`, `range`, `list`, `dict`, `set`,
   `tuple`, `str`, `int`, `float`, `bool`, `enumerate`, `zip`, `any`, `all`, `isinstance`)
   and passes a defensive deep copy of `df` so live application state cannot be mutated.

3. **Execution Timeout Guard:**
   Executes the compiled code object inside a separate Python process with a configurable
   wall-clock timeout (default 5.0 seconds) to guard against accidental infinite loops.
"""

from __future__ import annotations

import ast
import io
import json
import os
import subprocess
import sys
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Set

import numpy as np
import pandas as pd

# Strict allowlist of pure, side-effect-free Python builtins
SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "pow": pow,
    "range": range,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
}

# Identifiers strictly forbidden anywhere in LLM-generated ASTs
FORBIDDEN_NAMES: Set[str] = {
    "__import__",
    "__builtins__",
    "__loader__",
    "__spec__",
    "open",
    "exec",
    "eval",
    "compile",
    "input",
    "breakpoint",
    "getattr",
    "setattr",
    "delattr",
    "hasattr",
    "globals",
    "locals",
    "vars",
    "dir",
    "memoryview",
    "type",
    "object",
    "super",
    "os",
    "sys",
    "subprocess",
    "socket",
    "urllib",
    "requests",
    "httpx",
    "http",
    "pathlib",
    "shutil",
    "pickle",
    "marshal",
    "importlib",
    "ctypes",
    "builtins",
    "duckdb",
}

# Dangerous pandas / numpy / object methods blocked to prevent file I/O, network fetches, or eval
FORBIDDEN_ATTRIBUTES: Set[str] = {
    "read_csv",
    "read_parquet",
    "read_excel",
    "read_json",
    "read_html",
    "read_sql",
    "read_sql_query",
    "read_sql_table",
    "read_pickle",
    "read_feather",
    "read_hdf",
    "read_table",
    "read_fwf",
    "read_clipboard",
    "to_csv",
    "to_parquet",
    "to_excel",
    "to_json",
    "to_html",
    "to_sql",
    "to_pickle",
    "to_feather",
    "to_hdf",
    "to_clipboard",
    "eval",
    "query",
    "system",
    "popen",
    "spawn",
    "load",
    "save",
    "savez",
    "savetxt",
    "loadtxt",
    "fromfile",
    "tofile",
    "memmap",
}

FORBIDDEN_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.ClassDef,
    ast.With,
    ast.AsyncWith,
    ast.AsyncFunctionDef,
    ast.AsyncFor,
)


# Deliberately restrict the pandas/numpy surface. Unknown methods fail closed
# before either process executes the query.
ANALYTIC_ATTRIBUTES = set("""
DataFrame Series Timestamp Timedelta Grouper Index RangeIndex NaT NA nan inf
concat merge crosstab pivot_table cut qcut to_datetime to_numeric isna notna
abs add agg aggregate all any argmax argmin as_index ascending assign astype
at between bool clip columns compare contains copy corr corrwith count cov cummax
cummin cumprod cumsum date day day_name dayofweek describe diff div drop
drop_duplicates dropna dt dtype dtypes duplicated empty endswith eq explode fillna
first floor ge get groupby gt head iat idxmax idxmin iloc index isin isnull
item items join keys last le len loc log log10 log1p lower lt map mask max mean
median melt merge min mode month month_name mul name names ndim ne nlargest
notna notnull nsmallest nunique pct_change period pivot pow prod quantile quarter
rank reindex rename rename_axis replace resample reset_index rolling round select_dtypes
set_index shape shift size sort_index sort_values sqrt stack startswith std str
strftime strip sub sum tail title to_dict to_frame to_list to_numpy to_period
to_timestamp tolist transpose T unique unstack upper value_counts values var
week weekday where year year_month zeros minimum maximum average percentile
""".split())


class SandboxSecurityError(Exception):
    """Raised when generated code violates the AST sandbox security policy."""


@dataclass
class SandboxExecutionResult:
    """Outcome of executing LLM-generated code inside the restricted sandbox."""

    success: bool
    result_df: Optional[pd.DataFrame] = None
    raw_result: Any = None
    error: Optional[str] = None
    security_blocked: bool = False
    elapsed_ms: float = 0.0
    cleaned_code: str = ""


def extract_python_code(raw_llm_output: str) -> str:
    """Extract Python source code from Markdown fences if present."""
    match = re.search(r"```(?:python|py)?\s*\n(.*?)```", raw_llm_output, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return raw_llm_output.strip().strip("`").strip()


def validate_code_ast(code: str) -> ast.Module:
    """Parse and statically audit generated Python code against the security policy.

    Raises SandboxSecurityError if any disallowed construct, import, dunder attribute,
    forbidden identifier, or I/O method is detected.
    """
    if not code or not code.strip():
        raise SandboxSecurityError("Empty code block cannot be executed.")

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise SyntaxError(f"Generated code contains a syntax error: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.While, ast.For, ast.Delete, ast.Raise, ast.Try)):
            raise SandboxSecurityError("Use vectorized pandas expressions.")
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id not in SAFE_BUILTINS:
                raise SandboxSecurityError("Only approved functions may be called.")
            if not isinstance(node.func, (ast.Name, ast.Attribute)):
                raise SandboxSecurityError("Indirect function calls are not allowed.")
        if isinstance(node, FORBIDDEN_AST_NODES):
            raise SandboxSecurityError(
                f"Blocked forbidden construct '{type(node).__name__}'. "
                "Imports, classes, context managers, and scope escapes are not permitted."
            )

        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            raise SandboxSecurityError(
                f"Blocked forbidden identifier '{node.id}' in sandboxed execution."
            )

        if isinstance(node, ast.Attribute):
            if node.attr.startswith("__") or node.attr.endswith("__"):
                raise SandboxSecurityError(
                    f"Blocked dunder attribute access '.{node.attr}' to prevent sandbox escape."
                )
            if node.attr in FORBIDDEN_ATTRIBUTES or node.attr not in ANALYTIC_ATTRIBUTES:
                raise SandboxSecurityError(
                    f"Blocked unapproved attribute '.{node.attr}' in sandboxed execution."
                )

    return tree


def normalize_result_to_dataframe(raw_result: Any) -> pd.DataFrame:
    """Convert a scalar, Series, dict, list, or DataFrame result into a clean pandas DataFrame."""
    if isinstance(raw_result, pd.DataFrame):
        out = raw_result.copy()
        # Sorting and filtering leave unnamed row numbers behind. Keep real
        # grouping labels, including named integer years and multi-level keys.
        row_numbers = out.index.name is None and pd.api.types.is_integer_dtype(out.index.dtype)
        return out.reset_index(drop=row_numbers)
    if isinstance(raw_result, pd.Series):
        name = raw_result.name if raw_result.name is not None else "value"
        return raw_result.reset_index(name=str(name))
    if isinstance(raw_result, dict):
        try:
            return pd.DataFrame(raw_result)
        except ValueError:
            return pd.DataFrame([raw_result])
    if isinstance(raw_result, (list, tuple)):
        if len(raw_result) > 0 and isinstance(raw_result[0], dict):
            return pd.DataFrame(raw_result)
        return pd.DataFrame({"value": list(raw_result)})
    return pd.DataFrame({"result": [raw_result]})


def execute_sandboxed_code(
    code: str,
    df: pd.DataFrame,
    timeout_seconds: float = 5.0,
) -> SandboxExecutionResult:
    """Validate and execute LLM-generated pandas code inside the hardened sandbox."""
    cleaned_code = extract_python_code(code)
    t0 = time.perf_counter()

    try:
        validate_code_ast(cleaned_code)
    except SandboxSecurityError as exc:
        return SandboxExecutionResult(
            success=False,
            error=str(exc),
            security_blocked=True,
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            cleaned_code=cleaned_code,
        )
    except SyntaxError as exc:
        return SandboxExecutionResult(
            success=False,
            error=str(exc),
            security_blocked=False,
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            cleaned_code=cleaned_code,
        )

    # A thread timeout cannot stop the running code. communicate() enforces
    # the deadline across startup, execution and output, then reaps the child.
    try:
        buf = io.BytesIO()
        buf.write(json.dumps(cleaned_code).encode() + b"\n")
        df.reset_index(drop=True).to_feather(buf)
        worker = subprocess.run(
            [sys.executable, "-I", os.path.abspath(__file__)],
            input=buf.getvalue(),
            capture_output=True,
            timeout=timeout_seconds,
            env={key: os.environ[key] for key in ("SYSTEMROOT", "TMPDIR", "TEMP", "TMP", "PATH")
                 if key in os.environ},
        )
        if worker.returncode:
            return SandboxExecutionResult(
                success=False, error=worker.stderr.decode(errors="replace").strip()[-1000:] or "Worker failed.",
                elapsed_ms=round((time.perf_counter() - t0) * 1000, 2), cleaned_code=cleaned_code,
            )
        result_df = pd.read_feather(io.BytesIO(worker.stdout))
        return SandboxExecutionResult(
            success=True,
            result_df=result_df,
            raw_result=result_df,
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            cleaned_code=cleaned_code,
        )
    except subprocess.TimeoutExpired:
        return SandboxExecutionResult(
            success=False,
            error=f"Sandboxed code execution timed out after {timeout_seconds:.1f}s.",
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            cleaned_code=cleaned_code,
        )
    except Exception as exc:
        return SandboxExecutionResult(
            success=False,
            error=f"{type(exc).__name__}: {exc}",
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            cleaned_code=cleaned_code,
        )


def _execute_worker() -> None:
    """Read the validated query and columnar data from the parent process."""
    code = json.loads(sys.stdin.buffer.readline())
    frame = pd.read_feather(io.BytesIO(sys.stdin.buffer.read()))
    namespace = {"__builtins__": dict(SAFE_BUILTINS), "df": frame, "pd": pd, "np": np}
    compiled = compile(validate_code_ast(code), filename="<llm_sandbox>", mode="exec")
    exec(compiled, namespace)
    if "result" not in namespace:
        raise ValueError("Executed code did not assign a result variable.")
    result = normalize_result_to_dataframe(namespace["result"]).reset_index(drop=True)
    result.columns = [" / ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in result.columns]
    output = io.BytesIO()
    result.to_feather(output)
    sys.stdout.buffer.write(output.getvalue())


if __name__ == "__main__":
    try:
        _execute_worker()
    except Exception as exc:
        sys.exit(f"{type(exc).__name__}: {exc}")
