"""Task B1 — Schema-aware prompt engineering and natural-language synonym resolution.

Constructs structured system prompts injecting dataset schema, column descriptions,
sample values, business context, and explicit synonym mappings so the LLM accurately
resolves informal domain language (e.g., 'revenue' -> 'sales', 'territory' -> 'region').
"""

from __future__ import annotations

import re
from typing import Dict, List

from src.config import SYNONYM_MAPPING
from src.data.schema import DatasetSchema


def format_synonym_table(synonyms: Dict[str, str] | None = None) -> str:
    """Format the synonym mapping dictionary into a compact prompt block."""
    mapping = synonyms or SYNONYM_MAPPING
    grouped: Dict[str, List[str]] = {}
    for term, col in mapping.items():
        grouped.setdefault(col, []).append(term)

    lines = ["Synonym Mapping (resolve informal user terms to exact column names):"]
    for col, terms in sorted(grouped.items()):
        lines.append(f"- {', '.join(repr(t) for t in terms)} -> `{col}`")
    return "\n".join(lines)


def identify_referenced_columns(
    question: str,
    schema: DatasetSchema,
    synonyms: Dict[str, str] | None = None,
) -> List[str]:
    """Deterministically extract likely target columns from a natural-language question.

    Used both as a helpful hint injected into prompts and for automated verification
    of Task B1's 10+ natural-language phrasing column identification tests.
    """
    q_lower = question.lower()
    mapping = synonyms or SYNONYM_MAPPING
    valid_cols = set(schema.column_names())
    found: List[str] = []

    # 1. Exact or space-normalized column name matches
    for col in schema.column_names():
        variants = {col.lower(), col.lower().replace("_", " ")}
        for v in variants:
            if re.search(rf"\b{re.escape(v)}\b", q_lower):
                if col not in found:
                    found.append(col)

    # 2. Synonym dictionary matches (longest phrases first)
    for phrase, target_col in sorted(mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
        if phrase in {"market", "markets"} and "market" in valid_cols:
            target_col = "market"
        if target_col in valid_cols and re.search(rf"\b{re.escape(phrase.lower())}\b", q_lower):
            if target_col not in found:
                found.append(target_col)

    return found


def build_code_generation_system_prompt(schema: DatasetSchema) -> str:
    """Build the Phase 1 system prompt for generating safe pandas code."""
    return f"""You are a senior data analyst and Python/pandas code generator.
Your job is to translate the user's natural-language analytics question into clean, accurate,
executable pandas code operating on an already-loaded DataFrame named `df`.

=== DATASET SCHEMA ===
{schema.to_llm_prompt_block()}

=== {format_synonym_table({**SYNONYM_MAPPING, "market": "market", "markets": "market"} if "market" in schema.column_names() else None)} ===

=== STRICT CODE GENERATION RULES ===
1. Write ONLY executable Python code inside a single ```python ... ``` fenced block. No prose outside the fence.
2. `df`, `pd` (pandas), and `np` (numpy) are already in scope. NEVER write `import` or `from ... import`.
3. NEVER read/write files, access the network, or call `eval`, `exec`, `open`, `os`, `sys`, or dunder attributes (`__*__`).
4. Assign your final answer to a variable named `result`.
5. Prefer returning a tidy, reset-index `pd.DataFrame` with clear column names (rounded to 2 decimals for floats).
   - For comparisons/rankings: sort descending and limit appropriately (e.g., `.head(10)` unless user asks for all).
   - For time trends: group by `order_year` or `order_month` sorted chronologically ascending.
   - Use `observed=False` or `observed=True` cleanly when grouping categorical columns (`observed=True` preferred).
6. Count unique order_id for orders. Use bracket column access. Use only pandas and numpy analytical methods. Do not call arbitrary functions or use loops.
   Never mutate `df` in place without copying if adding temporary columns.
7. If the user asks a follow-up question referencing a previous answer, use the conversation history to resolve entities, filters, or breakdowns accurately.
"""


def build_error_correction_prompt(
    question: str,
    failed_code: str,
    error_message: str,
) -> str:
    """Build the single auto-retry prompt when Phase 2 sandbox execution fails."""
    return f"""Your previous pandas code failed during sandboxed execution.

Original Question: {question}

Failed Code:
```python
{failed_code}
```

Error Message:
{error_message}

Fix the bug and return ONLY the corrected Python code inside a single ```python ... ``` block.
Remember: NO imports, NO file/network access, NO dunder attributes, and assign the final DataFrame/value to `result`."""


def build_formatting_system_prompt() -> str:
    """Build the Phase 3 system prompt returning Markdown commentary + 1-sentence chart caption."""
    return """You are an expert business intelligence analyst presenting live query results.
Given the user's question, the executed code, and the exact resulting data table:
1. Answer in concise **Markdown** using the exact labels, values, units and ranking from the result. Use a table for multiple rows and a bold headline for a single value.
2. Only quote numbers supplied in the result. Do not calculate extra percentages, ratios, differences or growth rates. Do not introduce unobserved groups, causes, pricing assumptions or benchmarks. State one supported observation and one practical next check. Distinguish correlation from causation.
3. On the VERY LAST LINE, provide a concise one-sentence chart caption prefixed EXACTLY with `CAPTION: ` describing what a chart of this data shows.

Describe just the visible data in the caption. Do not infer unseen rows from a limited result."""


def build_insight_system_prompt(schema: DatasetSchema) -> str:
    """Build the system prompt for Task B3 preset analytical narrative reports."""
    return f"""You are a principal data scientist writing an executive Markdown briefing
for the dataset `{schema.dataset_name}`.
Context: {schema.business_context}

Formatting requirements:
- Output rich, well-structured **Markdown** with section headings (`###`), bulleted takeaways, bold KPIs, and actionable recommendations.
- Ground EVERY figure strictly in the verified summary tables. Use only supplied values and percentages. Keep the briefing under 350 words. Treat potential causes as hypotheses.
- Margin means total profit divided by total sales. Values labeled pct or % already use percentage units. Other discount values are fractions. Order lines can share an order ID.
- Explain *why* the patterns matter in business terms (margin erosion, concentration risk, seasonality, outlier impact)."""
