"""Task B4 — Sliding-window conversational memory manager (last 5 interactions).

Stores the five most recent question-answer interactions along with compact
summaries of generated code and query results so follow-up questions resolve
context accurately, and provides a one-click session reset method.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List


@dataclass
class ConversationTurn:
    """Single user-assistant analytical exchange stored in session memory."""

    question: str
    generated_code: str
    result_summary: str
    answer_markdown: str
    caption: str = ""


class ConversationMemory:
    """Fixed-size sliding-window history retaining the last `max_turns` interactions."""

    def __init__(self, max_turns: int = 5) -> None:
        self.max_turns = max_turns
        self._turns: Deque[ConversationTurn] = deque(maxlen=max_turns)

    def add_turn(self, turn: ConversationTurn) -> None:
        """Append a completed interaction, automatically evicting oldest beyond max_turns."""
        self._turns.append(turn)

    def reset(self) -> None:
        """Clear all stored conversation context (wired to UI Reset Session button)."""
        self._turns.clear()

    def get_turns(self) -> List[ConversationTurn]:
        """Return stored turns in chronological order."""
        return list(self._turns)

    def __len__(self) -> int:
        return len(self._turns)

    def to_code_gen_messages(self) -> List[Dict[str, str]]:
        """Serialize history into chat messages for Phase 1 code generation context."""
        msgs: List[Dict[str, str]] = []
        for turn in self._turns:
            msgs.append({"role": "user", "content": turn.question})
            assistant_ctx = (
                f"Executed code:\n```python\n{turn.generated_code}\n```\n"
                f"Result summary: {turn.result_summary}\nPrior answer: {turn.answer_markdown[:600]}"
            )
            msgs.append({"role": "assistant", "content": assistant_ctx})
        return msgs

    def to_formatting_context(self) -> str:
        """Render concise prior Q&A context for Phase 3 narrative continuity."""
        if not self._turns:
            return "None (first turn in session)."
        lines: List[str] = []
        for idx, turn in enumerate(self._turns, start=1):
            short_ans = turn.answer_markdown.replace("\n", " ")[:220]
            lines.append(f"Turn {idx} Q: {turn.question} | A: {short_ans}")
        return "\n".join(lines)
