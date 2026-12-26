"""Task D4 — Multi-Turn ReAct Reasoning Agent built from scratch (no agent frameworks).

Implements a structured Thought -> Action -> Observation loop where the LLM
autonomously chooses among 4 domain tools:
1. `inspect_schema`: Inspect column types, ranges, and distinct category values.
2. `query_data`: Execute sandboxed pandas analytics code via Task B2's AST sandbox.
3. `detect_anomalies`: Run Task D3's Isolation Forest anomaly detector on the dataset or slice.
4. `visualize_result`: Recommend and prepare an interactive visualization for the latest data.

Every reasoning step is captured in `ReActStep` records so the UI displays a full
collapsible Reasoning Chain Debug Panel.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from src.advanced.anomaly import detect_anomalies
from src.data.schema import DatasetSchema
from src.llm.client import LLMClient, LLMError
from src.llm.insights import _df_to_markdown_safe
from src.llm.prompts import format_synonym_table
from src.llm.sandbox import execute_sandboxed_code


@dataclass
class ReActStep:
    """Single Thought -> Action -> Observation step logged for the UI debug panel."""

    step_number: int
    thought: str
    action: str
    action_input: str
    observation: str
    elapsed_seconds: float


@dataclass
class ReActRunResult:
    """Final output and complete reasoning trace of a ReAct agent execution."""

    question: str
    success: bool
    final_answer: str
    steps: List[ReActStep] = field(default_factory=list)
    result_df: Optional[pd.DataFrame] = None
    recommended_chart_type: Optional[str] = None
    chart_caption: str = ""
    total_elapsed_s: float = 0.0
    error_message: Optional[str] = None


REACT_SYSTEM_TEMPLATE = """You are an analytics tool controller for `{dataset_name}`.
Respond with exactly one tool request and stop. The application will supply a real observation.
Never simulate an observation or emit multiple actions. Only conclude after receiving verified data.

=== DATASET SCHEMA SUMMARY ===
{schema_block}

=== {synonym_block} ===

=== AVAILABLE TOOLS ===
1. `inspect_schema`
   - Input: comma-separated column names (or `all`)
   - Purpose: Check column names, types and sample values before writing queries.
2. `query_data`
   - Input: executable Python/pandas code using `df`, `pd`, `np` that assigns the output to `result` (NO imports, NO file/network access, NO dunders).
   - Purpose: Run aggregations, filters, rankings, or comparisons on the live dataset.
3. `detect_anomalies`
   - Input: optional JSON filter like `{{"product_category": "Furniture", "contamination": 0.02}}` or `{{}}` for full slice.
   - Purpose: Run Isolation Forest ML anomaly detection and return top flagged outlier orders.
4. `visualize_result`
   - Input: preferred chart type (`auto`, `bar`, `line`, `scatter`, or `table`) and a short one-sentence caption separated by `|` (e.g., `bar | North America leads revenue across all categories.`).
   - Purpose: Attach an interactive visualization of the most recent `query_data` or `detect_anomalies` result to the final response.

=== STRICT OUTPUT FORMAT ===
On EVERY turn, respond using ONE of these two exact formats:

Format A (call a tool):
Thought: <short label for the operation>
Action: <one of: inspect_schema | query_data | detect_anomalies | visualize_result>
Action Input: <input for the tool; for query_data put code inside ```python ... ``` or plain code>

Format B (when you have enough verified tool observations to answer completely):
Final Answer: <up to 120 words in Markdown citing only verified numbers from Observations>

Rules:
- Start with query_data or detect_anomalies. Use a tidy DataFrame and observed=True for groups.
- After retrieving data, call visualize_result if a chart was requested. After the chart is configured, answer.
"""


def _parse_react_response(text: str) -> Dict[str, str]:
    """Parse Thought / Action / Action Input or Final Answer from raw LLM text."""
    thought_match = re.search(
        r"Thought\s*:\s*(.*?)(?=\n(?:Action|Final Answer)\s*:|\Z)",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    thought = thought_match.group(1).strip() if thought_match else ""

    final_match = re.search(r"Final Answer\s*:\s*(.*)", text, flags=re.DOTALL | re.IGNORECASE)
    if final_match:
        return {
            "type": "final",
            "thought": thought,
            "final_answer": final_match.group(1).strip(),
        }

    action_match = re.search(r"Action\s*:\s*([a-zA-Z0-9_]+)", text, flags=re.IGNORECASE)
    input_match = re.search(
        r"Action Input\s*:\s*(.*)",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if action_match:
        return {
            "type": "action",
            "thought": thought,
            "action": action_match.group(1).strip().lower(),
            "action_input": input_match.group(1).strip() if input_match else "",
        }

    # Graceful fallback: treat unstructured response as final answer
    return {
        "type": "final",
        "thought": "Synthesizing direct response.",
        "final_answer": text.strip(),
    }


class ReActAnalyticsAgent:
    """Custom multi-turn ReAct agent with 4 analytical tools and full reasoning trace."""

    def __init__(
        self,
        llm_client: LLMClient,
        schema: DatasetSchema,
        max_steps: int = 5,
    ) -> None:
        self.llm = llm_client
        self.schema = schema
        self.max_steps = max_steps

    def _complete(self, messages: List[Dict[str, str]], temperature: float) -> str:
        """Never run partial tool instructions or present a cut-off answer as complete."""
        response = self.llm.chat(messages, temperature=temperature)
        if response.truncated:
            raise LLMError("The model response was truncated. Narrow the question or raise the token limit.")
        return response.content

    def run(self, question: str, df: pd.DataFrame) -> ReActRunResult:
        """Execute the Thought -> Action -> Observation loop until Final Answer or max_steps."""
        t_start = time.perf_counter()
        system_prompt = REACT_SYSTEM_TEMPLATE.format(
            dataset_name=self.schema.dataset_name,
            schema_block=self.schema.to_llm_prompt_block(),
            synonym_block=format_synonym_table(),
        )

        messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Question: {question}"},
        ]

        steps: List[ReActStep] = []
        latest_df: Optional[pd.DataFrame] = None
        preferred_chart: Optional[str] = None
        chart_caption: str = ""

        for step_idx in range(1, self.max_steps + 1):
            step_t0 = time.perf_counter()
            try:
                content = self._complete(messages, temperature=0.1)
            except LLMError as exc:
                return ReActRunResult(
                    question=question,
                    success=False,
                    final_answer=f"### ReAct Agent Error\n\n{exc}",
                    steps=steps,
                    result_df=latest_df,
                    recommended_chart_type=preferred_chart,
                    chart_caption=chart_caption,
                    total_elapsed_s=round(time.perf_counter() - t_start, 2),
                    error_message=str(exc),
                )

            parsed = _parse_react_response(content)
            messages.append({"role": "assistant", "content": content})

            if parsed["type"] == "final":
                if latest_df is None or not parsed["final_answer"]:
                    return ReActRunResult(
                        question=question, success=False, steps=steps,
                        final_answer="No data-backed answer was produced. Try a more specific question.",
                        error_message="The agent did not verify its answer against the data.",
                        total_elapsed_s=round(time.perf_counter() - t_start, 2),
                    )
                steps.append(
                    ReActStep(
                        step_number=step_idx,
                        thought=parsed.get("thought") or "Ready to deliver final answer.",
                        action="final_answer",
                        action_input="",
                        observation="Completed reasoning chain.",
                        elapsed_seconds=round(time.perf_counter() - step_t0, 2),
                    )
                )
                return ReActRunResult(
                    question=question,
                    success=True,
                    final_answer=parsed["final_answer"],
                    steps=steps,
                    result_df=latest_df,
                    recommended_chart_type=preferred_chart,
                    chart_caption=chart_caption or f"ReAct agent analysis for: {question}",
                    total_elapsed_s=round(time.perf_counter() - t_start, 2),
                )

            action = parsed["action"]
            action_input = parsed["action_input"]
            observation, tool_df, chart_cfg = self._execute_tool(
                action=action,
                action_input=action_input,
                df=df,
                latest_df=latest_df,
            )
            if tool_df is not None:
                latest_df = tool_df
                preferred_chart = None
                chart_caption = ""
            if chart_cfg is not None:
                preferred_chart = chart_cfg.get("chart_type")
                chart_caption = chart_cfg.get("caption", chart_caption)

            steps.append(
                ReActStep(
                    step_number=step_idx,
                    thought=parsed.get("thought", ""),
                    action=action,
                    action_input=action_input,
                    observation=observation,
                    elapsed_seconds=round(time.perf_counter() - step_t0, 2),
                )
            )
            messages.append({"role": "user", "content": f"Observation:\n{observation}"})

        # Max steps reached: ask LLM once to synthesize Final Answer from gathered observations
        messages.append(
            {
                "role": "user",
                "content": "You have reached the step limit. Provide your `Final Answer:` now in Markdown based on the Observations above.",
            }
        )
        try:
            if latest_df is None:
                raise LLMError("The agent could not retrieve data within the step limit.")
            final_content = self._complete(messages, temperature=0.15)
            ans = _parse_react_response(final_content).get("final_answer")
            if not ans:
                raise LLMError("The agent did not return a final answer.")
        except LLMError as exc:
            return ReActRunResult(
                question=question, success=False, steps=steps, result_df=latest_df,
                error_message=str(exc), total_elapsed_s=round(time.perf_counter() - t_start, 2),
                final_answer=f"Agent reached max steps ({self.max_steps}) and final synthesis failed: {exc}",
            )

        return ReActRunResult(
            question=question,
            success=True,
            final_answer=ans,
            steps=steps,
            result_df=latest_df,
            recommended_chart_type=preferred_chart,
            chart_caption=chart_caption or f"ReAct agent analysis for: {question}",
            total_elapsed_s=round(time.perf_counter() - t_start, 2),
        )

    def _execute_tool(
        self,
        action: str,
        action_input: str,
        df: pd.DataFrame,
        latest_df: Optional[pd.DataFrame],
    ) -> tuple[str, Optional[pd.DataFrame], Optional[Dict[str, str]]]:
        """Dispatch a tool call safely and return (observation_text, optional_df, optional_chart_cfg)."""
        if action == "inspect_schema":
            requested = [c.strip() for c in action_input.split(",") if c.strip()]
            if not requested or requested == ["all"]:
                return self.schema.to_llm_prompt_block(), None, None
            lines = []
            for col in requested:
                if col in df.columns:
                    uniq = df[col].dropna().unique()[:15].tolist()
                    lines.append(
                        f"- `{col}` (dtype={df[col].dtype}, unique={df[col].nunique()}): "
                        f"sample values={uniq}"
                    )
                else:
                    lines.append(f"- `{col}`: NOT FOUND. Available columns: {list(df.columns)}")
            return "\n".join(lines), None, None

        if action == "query_data":
            exec_res = execute_sandboxed_code(action_input, df)
            if not exec_res.success or exec_res.result_df is None:
                return f"ERROR executing query_data: {exec_res.error}", None, None
            res_df = exec_res.result_df
            preview = _df_to_markdown_safe(res_df.head(15))
            obs = (
                f"Query succeeded in {exec_res.elapsed_ms:.1f}ms "
                f"({len(res_df):,} rows x {len(res_df.columns)} cols).\n{preview}"
            )
            return obs, res_df, None

        if action == "detect_anomalies":
            slice_df = df
            contamination = 0.02
            try:
                params = json.loads(action_input.strip() or "{}")
            except json.JSONDecodeError:
                return "ERROR: Supply anomaly filters as a JSON object.", None, None
            if not isinstance(params, dict):
                return "ERROR: Supply anomaly filters as a JSON object.", None, None
            try:
                contamination = float(params.pop("contamination", 0.02))
                for col, val in params.items():
                    if col not in slice_df.columns:
                        return f"ERROR: Unknown filter column {col}.", None, None
                    slice_df = slice_df[slice_df[col].astype(str) == str(val)]
                if slice_df.empty or not 0 < contamination <= 0.5:
                    return "ERROR: Check the filters and contamination (0 to 0.5).", None, None
                det = detect_anomalies(slice_df, method="isolation_forest", contamination=contamination)
            except (TypeError, ValueError, OverflowError):
                return "ERROR: Invalid anomaly parameters or insufficient numeric data.", None, None
            cols = [
                c
                for c in [
                    "order_id",
                    "region",
                    "country",
                    "product_category",
                    "sub_category",
                    "sales",
                    "discount",
                    "profit",
                    "anomaly_score",
                    "anomaly_driver",
                ]
                if c in det.anomalies_df.columns
            ]
            top_anom = det.anomalies_df.head(10)[cols]
            obs = (
                f"Isolation Forest flagged {det.anomaly_count:,} anomalies "
                f"({det.anomaly_pct}% of {det.total_rows:,} rows) in {det.elapsed_ms:.1f}ms.\n"
                f"{_df_to_markdown_safe(top_anom)}"
            )
            return obs, top_anom, None

        if action == "visualize_result":
            if latest_df is None or latest_df.empty:
                return "No query result DataFrame is available yet. Call `query_data` first.", None, None
            parts = [p.strip() for p in action_input.split("|", maxsplit=1)]
            ctype = parts[0].lower() if parts else "auto"
            if ctype not in {"auto", "bar", "line", "scatter", "table"}:
                ctype = "auto"
            caption = parts[1] if len(parts) > 1 else "Visualization of agent query results."
            return (
                f"Configured `{ctype}` visualization for the latest {len(latest_df):,}-row result.",
                None,
                {"chart_type": ctype, "caption": caption},
            )

        return (
            f"Unknown tool '{action}'. Choose strictly from: "
            "inspect_schema, query_data, detect_anomalies, visualize_result.",
            None,
            None,
        )
