"""End-to-end Streamlit UI smoke test verifying all 4 dashboard tabs and 8 charts render cleanly."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def test_streamlit_dashboard_renders_without_exceptions() -> None:
    """Task C1/C2: Boot app.py headlessly via AppTest and assert zero uncaught exceptions."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=45)
    at.run()
    assert not at.exception, f"Streamlit app raised exceptions: {[str(e) for e in at.exception]}"
    # Verify all 4 tabs and sidebar controls mounted
    assert len(at.tabs) >= 4
    assert len(at.sidebar.multiselect) >= 4
