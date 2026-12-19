"""Security and functional tests for the Task B2 AST-validated execution sandbox."""

from __future__ import annotations

import pandas as pd
import pytest

from src.llm.sandbox import execute_sandboxed_code


@pytest.fixture
def sample_df() -> pd.DataFrame:
    """Small synthetic DataFrame for sandbox tests."""
    return pd.DataFrame(
        {
            "region": ["North America", "Europe", "Asia Pacific", "North America"],
            "product_category": ["Technology", "Furniture", "Technology", "Office Supplies"],
            "sales": [1200.0, 450.0, 900.0, 300.0],
            "profit": [260.0, -40.0, 180.0, 95.0],
        }
    )


@pytest.mark.parametrize(
    "malicious_code",
    [
        "import os\nresult = os.listdir('.')",
        "from sys import exit\nresult = 1",
        "result = open('secret.txt', 'r').read()",
        "result = __import__('subprocess').check_output(['whoami'])",
        "result = ().__class__.__bases__[0].__subclasses__()",
        "result = eval('1 + 1')",
        "df.to_csv('exfil.csv')\nresult = df",
        "result = pd.read_csv('https://evil.example/data.csv')",
        "result = df.eval('sales + profit')",
        "import socket\nresult = socket.gethostname()",
    ],
)
def test_sandbox_blocks_malicious_payloads(sample_df: pd.DataFrame, malicious_code: str) -> None:
    """Verify AST validator blocks imports, file I/O, network calls, dunders, and eval."""
    res = execute_sandboxed_code(malicious_code, sample_df)
    assert not res.success
    assert res.security_blocked is True
    assert res.error is not None


def test_sandbox_executes_valid_pandas_and_isolates_df(sample_df: pd.DataFrame) -> None:
    """Verify legitimate pandas aggregation succeeds and does not mutate caller DataFrame."""
    code = """```python
df["temp_col"] = df["sales"] * 2
result = (
    df.groupby("region", as_index=False)
      .agg(total_sales=("sales", "sum"), total_profit=("profit", "sum"))
      .sort_values("total_sales", ascending=False)
)
```"""
    res = execute_sandboxed_code(code, sample_df)
    assert res.success is True
    assert res.result_df is not None
    assert len(res.result_df) == 3
    assert res.result_df.iloc[0]["region"] == "North America"
    # Verify deep-copy isolation: original sample_df must not gain 'temp_col'
    assert "temp_col" not in sample_df.columns
