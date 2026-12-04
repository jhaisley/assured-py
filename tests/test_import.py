"""Importing the SDK must be silent: no stdout, no crash on a cp1252 console."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("has_creds", [True, False])
def test_import_is_silent_on_a_cp1252_console(tmp_path: Path, has_creds: bool) -> None:
    env_file = "ASSURED_API_KEY=k\n"
    if has_creds:
        env_file += "ASSURED_USER=someone@example.com\nASSURED_PASS=not-a-real-password\n"
    (tmp_path / ".env").write_text(env_file, encoding="utf-8")

    env = {k: v for k, v in os.environ.items() if not k.startswith("ASSURED_")}
    env["PYTHONIOENCODING"] = "cp1252"
    env["PYTHONUTF8"] = "0"
    result = subprocess.run(
        [sys.executable, "-c", "import assured"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert "someone@example.com" not in result.stdout + result.stderr
