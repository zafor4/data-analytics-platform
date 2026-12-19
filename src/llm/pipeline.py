"""Task B2 — 3-Phase Natural Language to Code, Sandboxed Execution, and Formatting Pipeline.

Orchestrates:
- Phase 1 (Code Generation): Schema-aware + synonym-aware + conversation-aware pandas code gen.
- Phase 2 (Sandboxed Execution): AST security audit + restricted namespace execution, with
  automatic single-retry error correction if execution fails.
- Phase 3 (Formatting): Markdown narrative synthesis + one-sentence chart caption extraction.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src.data.schema import DatasetSchema
from src.llm.client import LLMClient, LLMError
from src.llm.memory import ConversationMemory, ConversationTurn
from src.llm.prompts import (
    build_code_generation_system_prompt,
    build_error_correction_prompt,
    build_formatting_system_prompt,
    identify_referenced_columns,
)
from src.llm.sandbox import SandboxExecutionResult, execute_sandboxed_code


@dataclass
class NLQueryResult:
    """Complete result object returned by the 3-phase NL query pipeline."""

    question: str
    success: bool
    answer_markdown: str
    caption: str = ""
    generated_code: str = ""
    result_df: Optional[pd.DataFrame] = None
    retried: bool = False
    initial_error: Optional[str] = None
    error_message: Optional[str] = None
    truncated_warning: bool = False
    identified_columns: List[str] = field(default_factory=list)
    phase_timings_s: Dict[str, float] = field(default_factory=dict)
    total_elapsed_s: float = 0.0


def _summarize_df_for_llm(df: pd.DataFrame, max_rows: int = 25) -> str:
    """Create a compact Markdown preview of a query result DataFrame for Phase 3."""
    preview = df.head(max_rows)
    header = f"Result shape: {len(df):,} rows x {len(df.columns)} columns."
    if len(df) > max_rows:
        header += f" Showing top {max_rows} rows."
    try:
        table_md = preview.to_markdown(index=False)
    except Exception:
        table_md = preview.to_string(index=False)
    return f"{header}\n\n{table_md}"


def _extract_caption_and_markdown(raw_text: str, fallback_question: str) -> Tuple[str, str]:
    """Separate the required `CAPTION: ...` line from the Markdown analytical body."""
    match = re.search(r"^\s*CAPTION\s*:\s*(.+)$", raw_text, flags=re.IGNORECASE | re.MULTILINE)
    if match:
        caption = match.group(1).strip().strip('"').strip("'")
        body = (raw_text[: match.start()] + raw_text[match.end() :]).strip()
        return body, caption
    fallback = f"Visualization summarizing query results for: {fallback_question}"
    return raw_text.strip(), fallback


class NLQueryPipeline:
    """End-to-end 3-phase Text-to-Code pipeline with auto-retry and 5-turn memory."""

    def __init__(
        self,
        llm_client: LLMClient,
        schema: DatasetSchema,
        memory: Optional[ConversationMemory] = None,
    ) -> None:
        self.llm = llm_client
        self.schema = schema
        self.memory = memory if memory is not None else ConversationMemory(max_turns=5)

    def run(self, question: str, df: pd.DataFrame) -> NLQueryResult:
        """Execute all three pipeline phases for a natural-language question."""
        t_start = time.perf_counter()
        timings: Dict[str, float] = {}
        identified_cols = identify_referenced_columns(question, self.schema)
        truncated_any = False

        # ------------------------------------------------------------------
        # PHASE 1: Schema-aware Code Generation
        # ------------------------------------------------------------------
        sys_prompt = build_code_generation_system_prompt(self.schema)
        user_msg = question
        if identified_cols:
            user_msg += f"\n\n[Schema hint — likely relevant columns: {', '.join(identified_cols)}]"

        messages = [{"role": "system", "content": sys_prompt}]
        messages.extend(self.memory.to_code_gen_messages())
        messages.append({"role": "user", "content": user_msg})

        try:
            code_resp = self.llm.chat(messages, temperature=0.05)
            timings["phase1_code_gen_s"] = code_resp.elapsed_seconds
            truncated_any = truncated_any or code_resp.truncated
        except LLMError as exc:
            return NLQueryResult(
                question=question,
                success=False,
                answer_markdown=f"### LLM Inference Error\n\n{exc}",
                error_message=str(exc),
                identified_columns=identified_cols,
                phase_timings_s=timings,
                total_elapsed_s=round(time.perf_counter() - t_start, 2),
            )

        # ------------------------------------------------------------------
        # PHASE 2: Sandboxed Execution (+ Single Auto-Retry on Failure)
        # ------------------------------------------------------------------
        exec_res: SandboxExecutionResult = execute_sandboxed_code(code_resp.content, df)
        timings["phase2_exec_s"] = round(exec_res.elapsed_ms / 1000.0, 4)
        retried = False
        initial_error: Optional[str] = None
        final_code = exec_res.cleaned_code

        if not exec_res.success:
            retried = True
            initial_error = exec_res.error
            retry_prompt = build_error_correction_prompt(
                question=question,
                failed_code=exec_res.cleaned_code,
                error_message=exec_res.error or "Unknown execution error.",
            )
            retry_messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": retry_prompt},
            ]
            try:
                retry_resp = self.llm.chat(retry_messages, temperature=0.0)
                timings["phase2_retry_llm_s"] = retry_resp.elapsed_seconds
                truncated_any = truncated_any or retry_resp.truncated
                exec_res = execute_sandboxed_code(retry_resp.content, df)
                timings["phase2_retry_exec_s"] = round(exec_res.elapsed_ms / 1000.0, 4)
                final_code = exec_res.cleaned_code
            except LLMError as exc:
                return NLQueryResult(
                    question=question,
                    success=False,
                    answer_markdown=f"### Auto-Retry Failed\n\nInitial error: `{initial_error}`\n\nRetry LLM error: {exc}",
                    generated_code=final_code,
                    retried=True,
                    initial_error=initial_error,
                    error_message=str(exc),
                    identified_columns=identified_cols,
                    phase_timings_s=timings,
                    total_elapsed_s=round(time.perf_counter() - t_start, 2),
                )

        if not exec_res.success or exec_res.result_df is None:
            return NLQueryResult(
                question=question,
                success=False,
                answer_markdown=(
                    "### Query Execution Failed (After Single Auto-Retry)\n\n"
                    f"- **Initial error:** `{initial_error}`\n"
                    f"- **Retry error:** `{exec_res.error}`\n\n"
                    "Try rephrasing your question or referencing specific column names from the schema."
                ),
                generated_code=final_code,
                retried=retried,
                initial_error=initial_error,
                error_message=exec_res.error,
                truncated_warning=truncated_any,
                identified_columns=identified_cols,
                phase_timings_s=timings,
                total_elapsed_s=round(time.perf_counter() - t_start, 2),
            )

        result_df = exec_res.result_df

        # ------------------------------------------------------------------
        # PHASE 3: Markdown Formatting & One-Sentence Chart Caption
        # ------------------------------------------------------------------
        result_summary = _summarize_df_for_llm(result_df)
        fmt_user_prompt = (
            f"Prior conversation context:\n{self.memory.to_formatting_context()}\n\n"
            f"User Question: {question}\n\n"
            f"Executed Code:\n```python\n{final_code}\n```\n\n"
            f"Query Result:\n{result_summary}"
        )
        fmt_messages = [
            {"role": "system", "content": build_formatting_system_prompt()},
            {"role": "user", "content": fmt_user_prompt},
        ]

        try:
            fmt_resp = self.llm.chat(fmt_messages, temperature=0.2)
            timings["phase3_format_s"] = fmt_resp.elapsed_seconds
            truncated_any = truncated_any or fmt_resp.truncated
            answer_md, caption = _extract_caption_and_markdown(fmt_resp.content, question)
        except LLMError as exc:
            # Graceful degradation: still return the valid query DataFrame even if Phase 3 fails
            answer_md = (
                f"Query executed successfully ({len(result_df):,} rows returned), "
                f"but narrative formatting encountered an error: `{exc}`."
            )
            caption = f"Query results for: {question}"

        # Persist interaction in 5-turn conversational memory (Task B4)
        compact_summary = result_df.head(5).to_dict(orient="records")
        self.memory.add_turn(
            ConversationTurn(
                question=question,
                generated_code=final_code,
                result_summary=str(compact_summary)[:450],
                answer_markdown=answer_md,
                caption=caption,
            )
        )

        return NLQueryResult(
            question=question,
            success=True,
            answer_markdown=answer_md,
            caption=caption,
            generated_code=final_code,
            result_df=result_df,
            retried=retried,
            initial_error=initial_error,
            truncated_warning=truncated_any,
            identified_columns=identified_cols,
            phase_timings_s=timings,
            total_elapsed_s=round(time.perf_counter() - t_start, 2),
        )
